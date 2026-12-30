"""V5 multi-retailer architecture: adapters, registry, outage handling.

Six-stage workflow: Ask -> Understand -> Search retailers -> Smart Filter
-> Instant Result -> Optional Secure Pay. The pay stage is disabled/planned
only: no stored credentials, no automatic orders; any future checkout
happens on the retailer's own site. See :func:`workflow_status`.

Honesty contract: no retailer is integrated. Amazon, Flipkart, Myntra,
AJIO, Croma, Reliance Digital, Meesho and Tata CLiQ are all
``blocked_by_authorization`` and disabled -- there is no authorized API or
feed agreement in place, and scraping / CAPTCHA or auth bypass are never
used. Their adapters never fabricate offers: ``search()`` raises a
structured :class:`AdapterBlockedError`. Config entries are environment
variable *names* only; values are never read here, and the mere presence
of a key would not constitute authorization anyway.

The only active adapter is :class:`HistoricalCatalogAdapter`, labelled
``source='historical_catalog'``, ``freshness='historical'`` everywhere.

No network call is made by this module. Retry / rate-limit / circuit-breaker
policy is configuration plus bookkeeping so a future authorized adapter can
be wired in without changing callers; delays are computed and recorded,
and actual sleeping happens only through a caller-injected ``sleeper``.
"""
from __future__ import annotations

import inspect
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Protocol, runtime_checkable

from backend.offers import Offer, group_offers_by_identity, offer_from_product

BLOCKED = 'blocked_by_authorization'
_BLOCKED_REASON = ('No authorized retailer API/feed agreement is in place. '
                   'Scraping and CAPTCHA/auth bypass are not permitted, so '
                   'no offers are fetched or simulated for this retailer.')


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
class AdapterError(Exception):
    """Base adapter failure. ``retryable`` drives the retry policy."""
    retryable = False
    status = 'error'

    def __init__(self, retailer, message):
        super().__init__(message)
        self.retailer = retailer
        self.message = message

    def to_dict(self, attempts=1, delays_s=()):
        return {'retailer': self.retailer, 'status': self.status,
                'error_type': type(self).__name__, 'reason': self.message,
                'retryable': self.retryable, 'attempts': attempts,
                'retry_delays_s': list(delays_s)}


class AdapterBlockedError(AdapterError):
    status = BLOCKED


class AdapterConfigError(AdapterError):
    status = 'misconfigured'


class AdapterTimeoutError(AdapterError):
    retryable = True
    status = 'timeout'


class AdapterRateLimitError(AdapterError):
    retryable = True
    status = 'rate_limited'


class AdapterOutageError(AdapterError):
    retryable = True
    status = 'outage'


class AdapterCircuitOpenError(AdapterError):
    status = 'circuit_open'


# --------------------------------------------------------------------------
# Policy configuration (no network, no sleeping unless injected)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 2
    backoff_base_s: float = 0.5
    backoff_multiplier: float = 2.0
    max_backoff_s: float = 8.0

    def delay_for(self, attempt):
        """Delay before retry number ``attempt`` (1-based)."""
        return min(self.max_backoff_s,
                   self.backoff_base_s * self.backoff_multiplier ** (attempt - 1))

    def should_retry(self, error, attempt):
        """``attempt`` is the number of attempts already made."""
        return bool(getattr(error, 'retryable', False)) \
            and attempt <= self.max_retries


@dataclass
class CircuitBreaker:
    """Opens after consecutive failures; half-opens after a cool-down.
    Clock is injectable so behaviour is deterministic in tests."""
    failure_threshold: int = 3
    reset_timeout_s: float = 60.0
    clock: Callable[[], float] = time.monotonic
    _failures: int = field(default=0, repr=False)
    _opened_at: float | None = field(default=None, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def state(self):
        if self._opened_at is None:
            return 'closed'
        if self.clock() - self._opened_at >= self.reset_timeout_s:
            return 'half_open'
        return 'open'

    @property
    def failure_count(self):
        return self._failures

    def allow_request(self):
        return self.state != 'open'

    def record_success(self):
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self):
        with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._opened_at = self.clock()


@dataclass
class RateLimiter:
    """Sliding-window limiter. ``check`` raises instead of queueing, so an
    over-limit source becomes an attributed partial failure."""
    max_requests: int = 60
    window_s: float = 60.0
    clock: Callable[[], float] = time.monotonic
    _timestamps: list = field(default_factory=list, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def check(self, retailer):
        now = self.clock()
        with self._lock:
            self._timestamps = [t for t in self._timestamps
                                if now - t < self.window_s]
            if len(self._timestamps) >= self.max_requests:
                raise AdapterRateLimitError(
                    retailer, f'rate limit {self.max_requests} requests/'
                              f'{self.window_s:g}s reached for {retailer}')
            self._timestamps.append(now)


@dataclass
class AdapterConfig:
    # timeout_s is configuration for a future authorized HTTP client; it is
    # not enforced around an injected synchronous callable (documented
    # limitation -- no thread is leaked to fake enforcement).
    timeout_s: float = 10.0
    rate_limit_per_minute: int = 60
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    circuit_failure_threshold: int = 3
    circuit_reset_timeout_s: float = 60.0


@dataclass(frozen=True)
class SearchQuery:
    text: str = ''
    category: str | None = None
    budget_max: float | None = None
    brands: tuple = ()
    limit: int = 40


def coerce_query(query):
    if isinstance(query, SearchQuery):
        return query
    if isinstance(query, dict):
        return SearchQuery(
            text=str(query.get('text') or query.get('query') or ''),
            category=query.get('category'),
            budget_max=query.get('budget_max', query.get('budget')),
            brands=tuple(query.get('brands') or ()),
            limit=int(query.get('limit') or 40))
    return SearchQuery(text=str(query or ''))


# --------------------------------------------------------------------------
# Adapter interface
# --------------------------------------------------------------------------
@runtime_checkable
class RetailerAdapter(Protocol):
    name: str
    status: str
    enabled: bool
    config_names: tuple

    def search(self, query) -> list[Offer]:
        ...

    def health(self) -> dict:
        ...


class BaseAdapter:
    """Shared bookkeeping: config, circuit breaker, rate limiter, status."""
    name = 'adapter'
    status = 'unknown'
    enabled = False
    is_retailer = True
    source = 'unknown'
    freshness = 'unknown'
    config_names: tuple = ()
    reason = ''

    def __init__(self, config=None):
        self.config = config or AdapterConfig()
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=self.config.circuit_failure_threshold,
            reset_timeout_s=self.config.circuit_reset_timeout_s)
        self.rate_limiter = RateLimiter(
            max_requests=self.config.rate_limit_per_minute, window_s=60.0)

    def search(self, query):  # pragma: no cover - overridden
        raise NotImplementedError

    def health(self):
        return {'name': self.name, 'status': self.status,
                'enabled': self.enabled, 'is_retailer': self.is_retailer,
                'source': self.source, 'freshness': self.freshness,
                'reason': self.reason,
                'config_names': list(self.config_names),
                'circuit_breaker': self.circuit_breaker.state,
                'timeout_s': self.config.timeout_s,
                'rate_limit_per_minute': self.config.rate_limit_per_minute}

    def search_result(self, query):
        """Structured single-adapter result; never raises AdapterError."""
        try:
            offers = self.search(query)
        except AdapterError as error:
            return {'retailer': self.name, 'status': error.status,
                    'offers': [], 'failure': error.to_dict()}
        return {'retailer': self.name, 'status': 'ok', 'offers': offers,
                'failure': None}


class BlockedRetailerAdapter(BaseAdapter):
    """A retailer with no authorized integration. Search always returns a
    structured blocked failure via exception; offers are never simulated."""
    status = BLOCKED
    enabled = False
    freshness = 'unknown'
    reason = _BLOCKED_REASON

    def __init__(self, name, config_names, config=None):
        super().__init__(config)
        self.name = name
        self.source = 'retailer:' + name.casefold().replace(' ', '_')
        self.config_names = tuple(config_names)

    def search(self, query):
        raise AdapterBlockedError(
            self.name, f'{self.name} is {BLOCKED}. {self.reason}')


class HistoricalCatalogAdapter(BaseAdapter):
    """The only active adapter: the recorded historical catalog.

    Wraps an injected search callable when provided (preferred: no DB
    coupling in tests/coordinator wiring). Without one it lazily uses
    ``backend.product_search.search_catalog``, which reads the catalog DB;
    if that is unavailable the failure surfaces as an attributed outage,
    never as fabricated offers."""
    name = 'Historical Catalog'
    status = 'active_historical_only'
    enabled = True
    is_retailer = False
    source = 'historical_catalog'
    freshness = 'historical'
    config_names = ()
    reason = ('Historical dataset only. Recorded prices are not current '
              'retailer prices; stock and delivery are not verified.')

    def __init__(self, search_fn=None, config=None):
        super().__init__(config)
        self._search_fn = search_fn

    def _default_search(self, query):
        from backend.product_search import search_catalog
        return search_catalog(query.text, category=query.category,
                              budget=query.budget_max, limit=query.limit)

    def _call(self, query):
        fn = self._search_fn or self._default_search
        if self._search_fn is None:
            return fn(query)
        # Injected callables may accept (text), (SearchQuery) or kwargs.
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            params = {}
        if 'category' in params or 'budget' in params or 'limit' in params:
            kwargs = {}
            if 'category' in params:
                kwargs['category'] = query.category
            if 'budget' in params:
                kwargs['budget'] = query.budget_max
            if 'limit' in params:
                kwargs['limit'] = query.limit
            return fn(query.text, **kwargs)
        if params and next(iter(params)) in ('query', 'search_query'):
            return fn(query)
        return fn(query.text)

    def search(self, query):
        query = coerce_query(query)
        try:
            records = self._call(query)
        except AdapterError:
            raise
        except Exception as error:
            raise AdapterOutageError(
                self.name, f'historical catalog search unavailable: '
                           f'{type(error).__name__}') from error
        offers = []
        for record in records or []:
            if isinstance(record, Offer):
                offers.append(record)
                continue
            try:
                offers.append(offer_from_product(record))
            except (ValueError, TypeError):
                continue  # quarantined record; never repaired by guessing
        return offers

    def health(self):
        health = super().health()
        health['backend'] = 'injected_search_callable' if self._search_fn \
            else 'backend.product_search.search_catalog (DB-backed, not pinged)'
        return health


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
# Config names only. No values are read; a present key is not authorization.
RETAILER_DEFINITIONS = (
    ('Amazon', ('AMAZON_API_KEY', 'AMAZON_API_SECRET', 'AMAZON_PARTNER_TAG')),
    ('Flipkart', ('FLIPKART_API_KEY', 'FLIPKART_API_SECRET')),
    ('Myntra', ('MYNTRA_API_KEY', 'MYNTRA_API_SECRET')),
    ('AJIO', ('AJIO_API_KEY', 'AJIO_API_SECRET')),
    ('Croma', ('CROMA_API_KEY', 'CROMA_API_SECRET')),
    ('Reliance Digital', ('RELIANCE_DIGITAL_API_KEY',
                          'RELIANCE_DIGITAL_API_SECRET')),
    ('Meesho', ('MEESHO_API_KEY', 'MEESHO_API_SECRET')),
    ('Tata CLiQ', ('TATA_CLIQ_API_KEY', 'TATA_CLIQ_API_SECRET')),
)


def retailer_adapters(config=None):
    """Fresh blocked adapters for the eight named retailers."""
    return [BlockedRetailerAdapter(name, names, config)
            for name, names in RETAILER_DEFINITIONS]


def all_adapters(historical_search_fn=None, config=None):
    return [HistoricalCatalogAdapter(historical_search_fn, config),
            *retailer_adapters(config)]


def get_adapter(name, historical_search_fn=None):
    wanted = str(name or '').casefold()
    for adapter in all_adapters(historical_search_fn):
        if adapter.name.casefold() == wanted:
            return adapter
    return None


def retailer_status(include_historical=True):
    """Per-retailer status table for UI/coordinator wiring."""
    adapters = all_adapters() if include_historical else retailer_adapters()
    return [{'name': a.name, 'status': a.status, 'enabled': a.enabled,
             'is_retailer': a.is_retailer, 'reason': a.reason,
             'config_names': list(a.config_names),
             'source': a.source, 'freshness': a.freshness}
            for a in adapters]


# --------------------------------------------------------------------------
# Multi-source search with partial results + failure attribution
# --------------------------------------------------------------------------
def search_all(query, adapters=None, *, sleeper=None):
    """Search enabled adapters (or an explicit adapter list).

    Default: only enabled adapters are attempted (today: historical
    catalog); blocked retailers are reported in ``sources_blocked``
    without being attempted. An explicit list is attempted as given, so
    outages/blocked sources surface in ``sources_failed`` with retry and
    circuit-breaker bookkeeping. Partial results are returned with
    attribution instead of failing the whole search."""
    query = coerce_query(query)
    explicit = adapters is not None
    if not explicit:
        adapters = [a for a in all_adapters() if a.enabled]
    offers, succeeded, failed = [], [], []
    for adapter in adapters:
        policy = getattr(getattr(adapter, 'config', None), 'retry_policy',
                         None) or RetryPolicy()
        breaker = getattr(adapter, 'circuit_breaker', None)
        limiter = getattr(adapter, 'rate_limiter', None)
        if breaker is not None and not breaker.allow_request():
            failed.append(AdapterCircuitOpenError(
                adapter.name, f'circuit breaker open for {adapter.name}; '
                              'source skipped until cool-down').to_dict(
                                  attempts=0))
            continue
        attempts, delays = 0, []
        while True:
            attempts += 1
            try:
                if limiter is not None:
                    limiter.check(adapter.name)
                found = adapter.search(query)
            except AdapterError as error:
                if policy.should_retry(error, attempts):
                    delay = policy.delay_for(attempts)
                    delays.append(delay)
                    if sleeper is not None:
                        sleeper(delay)
                    continue
                if breaker is not None and error.status != BLOCKED:
                    breaker.record_failure()
                failed.append(error.to_dict(attempts=attempts,
                                            delays_s=delays))
                break
            except Exception as error:  # unexpected adapter bug = outage
                wrapped = AdapterOutageError(
                    adapter.name, f'{adapter.name} search failed: '
                                  f'{type(error).__name__}')
                if policy.should_retry(wrapped, attempts):
                    delay = policy.delay_for(attempts)
                    delays.append(delay)
                    if sleeper is not None:
                        sleeper(delay)
                    continue
                if breaker is not None:
                    breaker.record_failure()
                failed.append(wrapped.to_dict(attempts=attempts,
                                              delays_s=delays))
                break
            if breaker is not None:
                breaker.record_success()
            succeeded.append({'name': adapter.name, 'source': adapter.source,
                              'freshness': adapter.freshness,
                              'offer_count': len(found or []),
                              'attempts': attempts})
            offers.extend(found or [])
            break
    blocked = [] if explicit else [
        {'name': a.name, 'status': a.status, 'reason': a.reason}
        for a in retailer_adapters()]
    return {'query': query.text, 'offers': offers,
            'groups': group_offers_by_identity(offers),
            'partial': bool(failed) and bool(succeeded),
            'complete_failure': bool(failed) and not succeeded,
            'sources_succeeded': succeeded, 'sources_failed': failed,
            'sources_blocked': blocked,
            'freshness_note': ('Historical catalog prices are recorded '
                               'dataset prices, not current retailer prices.'
                               if any(s['freshness'] == 'historical'
                                      for s in succeeded) else None)}


# --------------------------------------------------------------------------
# Six-stage workflow
# --------------------------------------------------------------------------
class WorkflowStage(Enum):
    ASK = 'ask'
    UNDERSTAND = 'understand'
    SEARCH_RETAILERS = 'search_retailers'
    SMART_FILTER = 'smart_filter'
    INSTANT_RESULT = 'instant_result'
    OPTIONAL_SECURE_PAY = 'optional_secure_pay'


def workflow_status():
    """Ask -> Understand -> Search retailers -> Smart Filter -> Instant
    Result -> Optional Secure Pay (disabled/planned)."""
    return [
        {'stage': WorkflowStage.ASK.value, 'label': 'Ask',
         'status': 'active', 'detail': 'User states what they need.'},
        {'stage': WorkflowStage.UNDERSTAND.value, 'label': 'Understand',
         'status': 'active',
         'detail': 'Deterministic intent + constraint extraction '
                   '(backend.intent.classify, backend.best_picks).'},
        {'stage': WorkflowStage.SEARCH_RETAILERS.value,
         'label': 'Search retailers', 'status': 'historical_catalog_only',
         'detail': 'All eight named retailers are '
                   'blocked_by_authorization; only the historical catalog '
                   'adapter is active. No scraping, no simulated offers.'},
        {'stage': WorkflowStage.SMART_FILTER.value, 'label': 'Smart Filter',
         'status': 'active',
         'detail': 'Mandatory constraints first, then best overall / '
                   'best value selection (backend.best_picks).'},
        {'stage': WorkflowStage.INSTANT_RESULT.value,
         'label': 'Instant Result', 'status': 'active',
         'detail': 'One or two focused picks with freshness and '
                   'review-evidence labels.'},
        {'stage': WorkflowStage.OPTIONAL_SECURE_PAY.value,
         'label': 'Optional Secure Pay', 'status': 'disabled',
         'detail': 'Planned only. No stored credentials and no automatic '
                   'orders; any future checkout happens on the '
                   "retailer's own site."},
    ]
