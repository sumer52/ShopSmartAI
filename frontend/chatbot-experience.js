/**
 * Pure helpers for the ShopSmart chatbot experience.
 *
 * Design rules enforced here:
 * - No DOM access and no direct localStorage access. Persistence is only
 *   possible through the injectable adapter returned by createMemoryStore().
 * - Cross-session memory is consent-gated. sanitizeMemory() preserves a
 *   draft so the UI can show/edit it, but memoryForChat() exposes nothing
 *   unless consent === true, and personal ranking / watch alerts stay off
 *   without their own explicit opt-ins.
 * - Honesty over polish: retailer rows never claim a live feed, review
 *   evidence is "insufficient" below a real evidence floor, image matches
 *   are never claimed exact, and watch alerts only fire from authorized
 *   live offers. No fake notifications are ever produced.
 * - Inputs are never mutated; ranked/annotated products are copies.
 */
import { parseProductTitle } from './shopping-ui.js';

// ---------------------------------------------------------------------------
// Small shared utilities
// ---------------------------------------------------------------------------

const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const normKey = (value) => String(value ?? '').trim().toLowerCase();

function cleanString(value, maxLength = 80) {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const text = String(value).replace(/\s+/g, ' ').trim();
  if (!text) return null;
  return text.slice(0, maxLength);
}

/** Positive finite number (accepts numeric strings), capped; otherwise null. */
function cleanPositiveNumber(value, cap = 10_000_000) {
  let num = null;
  if (typeof value === 'number') num = value;
  else if (typeof value === 'string') {
    const stripped = value.replace(/[₹,\s]/g, '');
    if (/^\d+(\.\d+)?$/.test(stripped)) num = Number(stripped);
  } else if (isObject(value)) {
    // Budget objects such as { max: 50000 } or { max_price: 50000 }.
    num = cleanPositiveNumber(value.max ?? value.max_price ?? value.maxPrice ?? value.amount, cap);
  }
  if (num === null || !Number.isFinite(num) || num <= 0) return null;
  return Math.min(Math.round(num * 100) / 100, cap);
}

/** Trimmed, de-duplicated (case-insensitive) string list with caps. */
function cleanList(value, { maxItems = 10, maxLength = 60 } = {}) {
  let items = [];
  if (Array.isArray(value)) items = value;
  else if (typeof value === 'string') items = value.split(',');
  const seen = new Set();
  const out = [];
  for (const item of items) {
    const text = cleanString(item, maxLength);
    if (!text) continue;
    const key = text.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(text);
    if (out.length >= maxItems) break;
  }
  return out;
}

const formatINR = (amount) =>
  new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);

const productIdOf = (product) =>
  isObject(product) ? cleanString(product.id ?? product.product_id ?? product.productId, 120) : null;
const productBrandOf = (product) => (isObject(product) ? cleanString(product.brand, 60) : null);
const productPriceOf = (product) =>
  isObject(product) ? cleanPositiveNumber(product.price ?? product.current_price ?? product.sale_price) : null;
const productTitleOf = (product) =>
  (isObject(product) && cleanString(product.display_title ?? parseProductTitle(product.title ?? product.name).displayTitle, 120)) || 'that product';

function productText(product) {
  if (!isObject(product)) return '';
  const parts = [
    product.title, product.name, product.brand, product.category, product.subcategory,
    product.product_type, product.use_case, product.useCase, product.description,
  ];
  for (const key of ['tags', 'features', 'attributes', 'keywords']) {
    if (Array.isArray(product[key])) parts.push(product[key].join(' '));
    else if (typeof product[key] === 'string') parts.push(product[key]);
  }
  return parts.filter(Boolean).join(' ').toLowerCase();
}

// ---------------------------------------------------------------------------
// Consent-gated cross-session memory
// ---------------------------------------------------------------------------

export const MEMORY_CAPS = Object.freeze({
  budget: 10_000_000,
  brands: 10,
  excludedBrands: 10,
  priorities: 6,
  feedbackBrands: 10,
  brandLength: 60,
  sizeLength: 24,
  useCaseLength: 80,
  priorityLength: 40,
});

/** A fresh, empty memory. Every call returns new arrays/objects. */
export function clearMemory() {
  return {
    consent: false,
    personalRanking: false,
    alertsConsent: false,
    budget: null,
    brand: null,
    brands: [],
    size: null,
    useCase: null,
    priorities: [],
    excludedBrands: [],
    feedback: { likedBrands: [], dislikedBrands: [], maxPriceHint: null },
  };
}

/**
 * Normalize untrusted memory input into the canonical shape.
 * Invalid values are dropped and lists are capped. A draft is preserved
 * even without consent (so the UI can show what *would* be saved), but
 * nothing is exposed to chat/ranking/alerts until consent is true —
 * see memoryForChat(), personalRank() and evaluateWatches().
 */
export function sanitizeMemory(raw) {
  const memory = clearMemory();
  if (!isObject(raw)) return memory;

  memory.consent = raw.consent === true;
  memory.personalRanking = (raw.personalRanking ?? raw.personal_ranking) === true;
  memory.alertsConsent = (raw.alertsConsent ?? raw.alerts_consent) === true;
  memory.budget = cleanPositiveNumber(raw.budget ?? raw.max_price ?? raw.maxPrice, MEMORY_CAPS.budget);
  memory.size = cleanString(raw.size, MEMORY_CAPS.sizeLength);
  memory.useCase = cleanString(raw.useCase ?? raw.use_case, MEMORY_CAPS.useCaseLength);
  memory.priorities = cleanList(raw.priorities, {
    maxItems: MEMORY_CAPS.priorities,
    maxLength: MEMORY_CAPS.priorityLength,
  });
  memory.excludedBrands = cleanList(raw.excludedBrands ?? raw.excluded_brands ?? raw.exclude_brands, {
    maxItems: MEMORY_CAPS.excludedBrands,
    maxLength: MEMORY_CAPS.brandLength,
  });

  const excluded = new Set(memory.excludedBrands.map((b) => b.toLowerCase()));
  let brands = cleanList(raw.brands, { maxItems: MEMORY_CAPS.brands, maxLength: MEMORY_CAPS.brandLength });
  const singleBrand = cleanString(raw.brand, MEMORY_CAPS.brandLength);
  if (singleBrand && !brands.some((b) => b.toLowerCase() === singleBrand.toLowerCase())) {
    brands = [singleBrand, ...brands].slice(0, MEMORY_CAPS.brands);
  }
  // An explicit exclusion wins over a saved preference for the same brand.
  brands = brands.filter((b) => !excluded.has(b.toLowerCase()));
  memory.brands = brands;
  memory.brand = brands[0] ?? null;

  const feedback = isObject(raw.feedback) ? raw.feedback : {};
  let liked = cleanList(feedback.likedBrands ?? feedback.liked_brands, {
    maxItems: MEMORY_CAPS.feedbackBrands,
    maxLength: MEMORY_CAPS.brandLength,
  });
  const disliked = cleanList(feedback.dislikedBrands ?? feedback.disliked_brands, {
    maxItems: MEMORY_CAPS.feedbackBrands,
    maxLength: MEMORY_CAPS.brandLength,
  });
  // A brand cannot be both liked and disliked; the dislike is the safer,
  // more recent-sounding signal, so it wins during sanitization.
  const dislikedKeys = new Set(disliked.map((b) => b.toLowerCase()));
  liked = liked.filter((b) => !dislikedKeys.has(b.toLowerCase()) && !excluded.has(b.toLowerCase()));
  memory.feedback = {
    likedBrands: liked,
    dislikedBrands: disliked,
    maxPriceHint: cleanPositiveNumber(
      feedback.maxPriceHint ?? feedback.max_price_hint,
      MEMORY_CAPS.budget,
    ),
  };
  return memory;
}

/**
 * The only view of memory that may influence a chat turn.
 * Returns {} unless consent === true, regardless of any saved draft values.
 */
export function memoryForChat(memory) {
  const clean = sanitizeMemory(memory);
  if (!clean.consent) return {};
  return {
    budget: clean.budget,
    brand: clean.brand,
    brands: [...clean.brands],
    size: clean.size,
    useCase: clean.useCase,
    priorities: [...clean.priorities],
    excludedBrands: [...clean.excludedBrands],
    personalRanking: clean.personalRanking,
    alertsConsent: clean.alertsConsent,
    feedback: {
      likedBrands: [...clean.feedback.likedBrands],
      dislikedBrands: [...clean.feedback.dislikedBrands],
      maxPriceHint: clean.feedback.maxPriceHint,
    },
  };
}

/**
 * Visible "what we remember" rows for the memory panel. Only fields with a
 * value appear, so the user sees exactly what is (or would be) remembered
 * and can delete individual rows via deleteMemoryField().
 */
export function memorySummary(memory) {
  const clean = sanitizeMemory(memory);
  const rows = [];
  if (clean.budget !== null) {
    rows.push({ field: 'budget', label: 'Budget', value: `Up to ${formatINR(clean.budget)}` });
  }
  if (clean.brands.length) {
    rows.push({ field: 'brand', label: 'Preferred brand', value: clean.brands.join(', ') });
  }
  if (clean.size) rows.push({ field: 'size', label: 'Size', value: clean.size });
  if (clean.useCase) rows.push({ field: 'useCase', label: 'Use case', value: clean.useCase });
  if (clean.priorities.length) {
    rows.push({ field: 'priorities', label: 'Priorities', value: clean.priorities.join(', ') });
  }
  if (clean.excludedBrands.length) {
    rows.push({
      field: 'excludedBrands',
      label: 'Excluded brands',
      value: clean.excludedBrands.join(', '),
    });
  }
  return rows;
}

const MEMORY_FIELD_ALIASES = {
  budget: 'budget',
  brand: 'brand',
  brands: 'brand',
  size: 'size',
  usecase: 'useCase',
  use_case: 'useCase',
  priorities: 'priorities',
  excludedbrands: 'excludedBrands',
  excluded_brands: 'excludedBrands',
  exclude_brands: 'excludedBrands',
  consent: 'consent',
  personalranking: 'personalRanking',
  personal_ranking: 'personalRanking',
  alertsconsent: 'alertsConsent',
  alerts_consent: 'alertsConsent',
  feedback: 'feedback',
  likedbrands: 'likedBrands',
  liked_brands: 'likedBrands',
  dislikedbrands: 'dislikedBrands',
  disliked_brands: 'dislikedBrands',
  maxpricehint: 'maxPriceHint',
  max_price_hint: 'maxPriceHint',
};

/** Return a copy of memory with one field cleared. Unknown fields are a no-op copy. */
export function deleteMemoryField(memory, field) {
  const clean = sanitizeMemory(memory);
  const canonical = MEMORY_FIELD_ALIASES[normKey(field).replace(/\s+/g, '')] ??
    MEMORY_FIELD_ALIASES[normKey(field)];
  if (!canonical) return clean;
  switch (canonical) {
    case 'budget': clean.budget = null; break;
    case 'brand': clean.brand = null; clean.brands = []; break;
    case 'size': clean.size = null; break;
    case 'useCase': clean.useCase = null; break;
    case 'priorities': clean.priorities = []; break;
    case 'excludedBrands': clean.excludedBrands = []; break;
    case 'consent':
      // Revoking consent also revokes the opt-ins that depend on it.
      clean.consent = false;
      clean.personalRanking = false;
      clean.alertsConsent = false;
      break;
    case 'personalRanking': clean.personalRanking = false; break;
    case 'alertsConsent': clean.alertsConsent = false; break;
    case 'feedback':
      clean.feedback = { likedBrands: [], dislikedBrands: [], maxPriceHint: null };
      break;
    case 'likedBrands': clean.feedback.likedBrands = []; break;
    case 'dislikedBrands': clean.feedback.dislikedBrands = []; break;
    case 'maxPriceHint': clean.feedback.maxPriceHint = null; break;
    default: break;
  }
  return sanitizeMemory(clean);
}

/**
 * Injectable storage adapter — the only persistence path. `storage` may be
 * localStorage-like ({getItem,setItem,removeItem}) or Map-like
 * ({get,set,delete}). Values are only written when consent === true;
 * saving a non-consented draft removes any previously stored memory.
 */
export function createMemoryStore(storage, key = 'shopsmart.chatbotMemory.v1') {
  const read = () => {
    if (!storage) return null;
    if (typeof storage.getItem === 'function') return storage.getItem(key);
    if (typeof storage.get === 'function') return storage.get(key);
    return null;
  };
  const write = (value) => {
    if (!storage) return false;
    if (typeof storage.setItem === 'function') { storage.setItem(key, value); return true; }
    if (typeof storage.set === 'function') { storage.set(key, value); return true; }
    return false;
  };
  const remove = () => {
    if (!storage) return false;
    if (typeof storage.removeItem === 'function') { storage.removeItem(key); return true; }
    if (typeof storage.delete === 'function') { storage.delete(key); return true; }
    return false;
  };
  return {
    load() {
      try {
        const raw = read();
        if (!raw) return clearMemory();
        return sanitizeMemory(typeof raw === 'string' ? JSON.parse(raw) : raw);
      } catch {
        return clearMemory();
      }
    },
    save(memory) {
      const clean = sanitizeMemory(memory);
      try {
        if (!clean.consent) {
          remove();
          return { saved: false, reason: 'no_consent', memory: clean };
        }
        return { saved: write(JSON.stringify(clean)), reason: null, memory: clean };
      } catch {
        return { saved: false, reason: 'storage_error', memory: clean };
      }
    },
    clear() {
      try { remove(); } catch { /* storage unavailable; nothing else to do */ }
      return clearMemory();
    },
  };
}

// ---------------------------------------------------------------------------
// One highest-value clarification question
// ---------------------------------------------------------------------------

const SIZED_CATEGORY = /(shoe|sneaker|footwear|sandal|clothing|apparel|fashion|shirt|t-?shirt|dress|jeans|trouser|pant|kurta|saree|jacket|hoodie|shorts|skirt|top\b)/i;
const FOOTWEAR_CATEGORY = /(shoe|sneaker|footwear|sandal|boot)/i;
const ANSWERED_NONE = new Set(['any', 'none', 'no preference', 'no-preference', 'open', 'all']);

function isKnownValue(value) {
  if (value === null || value === undefined || value === false) return false;
  if (typeof value === 'number') return Number.isFinite(value) && value > 0;
  if (Array.isArray(value)) return value.some((item) => isKnownValue(item));
  if (typeof value === 'string') return value.trim().length > 0;
  return true;
}

function budgetOptions(category) {
  let amounts = [1000, 5000, 10000, 25000, 50000];
  if (/(phone|laptop|tablet|tv|television|computer|macbook)/i.test(category ?? '')) {
    amounts = [15000, 30000, 50000, 100000];
  } else if (SIZED_CATEGORY.test(category ?? '')) {
    amounts = [1000, 2000, 5000, 10000];
  }
  return amounts.map((amount) => ({ label: `Under ${formatINR(amount)}`, value: amount }));
}

/**
 * Return exactly one clarification question — the highest-value unknown —
 * or null when nothing worth asking remains. Priority order:
 * category > budget > size (clothing/footwear only) > use_case > brand.
 * Known fields and fields in asked_questions are never re-asked.
 */
export function nextClarification(state) {
  const root = isObject(state) ? state : {};
  const criteria = isObject(root.criteria) ? root.criteria : {};
  const known = isObject(root.known) ? root.known : {};
  const preferences = isObject(root.preferences) ? root.preferences : {};
  // Saved memory only counts as "known" when the user consented to it.
  const memory = isObject(root.memory) && root.memory.consent === true
    ? sanitizeMemory(root.memory)
    : null;
  const pick = (...values) => values.find((value) => isKnownValue(value));

  const category = pick(root.category, criteria.category, known.category, preferences.category);
  const budget = pick(
    root.budget, root.max_price, root.maxPrice,
    criteria.budget, criteria.max_price, criteria.maxPrice,
    known.budget, preferences.budget, memory?.budget,
  );
  const size = pick(root.size, criteria.size, known.size, preferences.size, memory?.size);
  const useCase = pick(
    root.use_case, root.useCase, criteria.use_case, criteria.useCase,
    known.use_case, known.useCase, preferences.use_case, preferences.useCase, memory?.useCase,
  );
  const brand = pick(
    root.brand, root.brands, criteria.brand, criteria.brands,
    known.brand, known.brands, preferences.brand, preferences.brands, memory?.brands,
  );

  const askedRaw = root.asked_questions ?? root.askedQuestions ?? root.asked ?? [];
  const asked = new Set(
    (Array.isArray(askedRaw) ? askedRaw : [askedRaw]).map((entry) => {
      const field = isObject(entry) ? entry.field : entry;
      const key = normKey(field);
      return key === 'usecase' ? 'use_case' : key;
    }),
  );
  const answeredNone = (value) =>
    typeof value === 'string' && ANSWERED_NONE.has(value.trim().toLowerCase());

  const candidates = [
    {
      field: 'category',
      known: isKnownValue(category),
      valueScore: 100,
      reason: 'Category decides which products and filters are relevant at all.',
      question: 'What are you shopping for?',
      options: ['Phones', 'Laptops', 'Shoes', 'Clothing', 'Home appliances', 'Something else']
        .map((label) => ({ label, value: label.toLowerCase() })),
    },
    {
      field: 'budget',
      known: isKnownValue(budget),
      valueScore: 90,
      reason: 'Budget removes most unsuitable options in one step.',
      question: 'What budget should I stay within?',
      options: budgetOptions(typeof category === 'string' ? category : ''),
    },
    {
      field: 'size',
      // Size is only worth asking for clothing/footwear, and only once the
      // category is known to be a sized one.
      known: isKnownValue(size) || answeredNone(size) ||
        !(typeof category === 'string' && SIZED_CATEGORY.test(category)),
      valueScore: 80,
      reason: 'The wrong size makes an otherwise good pick unusable.',
      question: FOOTWEAR_CATEGORY.test(category ?? '')
        ? 'What shoe size should I look for?'
        : 'What size should I look for?',
      options: (FOOTWEAR_CATEGORY.test(category ?? '')
        ? ['UK 6', 'UK 7', 'UK 8', 'UK 9', 'UK 10', 'UK 11']
        : ['S', 'M', 'L', 'XL', 'XXL']
      ).map((label) => ({ label, value: label })),
    },
    {
      field: 'use_case',
      known: isKnownValue(useCase),
      valueScore: 70,
      reason: 'Use case separates otherwise similar products (for example gaming vs work).',
      question: 'What will you mainly use it for?',
      options: ['Everyday use', 'Work or study', 'Gaming', 'Travel', 'Sports or fitness']
        .map((label) => ({ label, value: label.toLowerCase() })),
    },
    {
      field: 'brand',
      known: isKnownValue(brand) || answeredNone(brand),
      valueScore: 50,
      reason: 'Brand preference narrows the shortlist, but good options exist across brands.',
      question: 'Any brand you prefer, or should I compare across brands?',
      // Never invent brand options; only offer brands the caller supplied.
      options: cleanList(root.brandOptions ?? root.brand_options ?? root.available_brands, {
        maxItems: 8,
        maxLength: MEMORY_CAPS.brandLength,
      }).map((label) => ({ label, value: label })),
    },
  ];

  const next = candidates.find((c) => !c.known && !asked.has(c.field));
  if (!next) return null;
  return {
    field: next.field,
    question: next.question,
    options: next.options,
    valueScore: next.valueScore,
    reason: next.reason,
  };
}

// ---------------------------------------------------------------------------
// Thumbs feedback with "why not?" — instant, explainable re-ranking
// ---------------------------------------------------------------------------

export const WHY_NOT_REASONS = Object.freeze([
  { id: 'too_expensive', label: 'Too expensive' },
  { id: 'wrong_brand', label: 'Wrong brand' },
  { id: 'missing_feature', label: 'Missing a feature I need' },
  { id: 'poor_reviews', label: 'Poor reviews' },
  { id: 'wrong_size', label: 'Wrong size' },
  { id: 'style', label: 'Not my style' },
  { id: 'already_own', label: 'I already own something like this' },
  { id: 'other', label: 'Another reason' },
].map((reason) => Object.freeze(reason)));

const whyNotLabel = (id) => WHY_NOT_REASONS.find((r) => r.id === id)?.label ?? null;

function normalizeVote(feedback) {
  const raw = feedback.vote ?? feedback.rating ?? feedback.thumbs ?? feedback.direction;
  if (raw === 1 || raw === true) return 'up';
  if (raw === -1 || raw === false) return 'down';
  const key = normKey(raw).replace(/[\s-]+/g, '_');
  if (['up', 'like', 'liked', 'thumbs_up', 'positive', 'yes'].includes(key)) return 'up';
  if (['down', 'dislike', 'disliked', 'thumbs_down', 'negative', 'no'].includes(key)) return 'down';
  return null;
}

function emptyLearned() {
  return { likedBrands: [], dislikedBrands: [], maxPriceHint: null, whyNot: null, productId: null, vote: null };
}

function mergeLearned(base, extra) {
  const merged = {
    likedBrands: cleanList([...base.likedBrands, ...extra.likedBrands], { maxItems: 10, maxLength: 60 }),
    dislikedBrands: cleanList([...base.dislikedBrands, ...extra.dislikedBrands], { maxItems: 10, maxLength: 60 }),
    maxPriceHint: [base.maxPriceHint, extra.maxPriceHint]
      .filter((v) => v !== null && v !== undefined)
      .reduce((min, v) => (min === null ? v : Math.min(min, v)), null),
    whyNot: extra.whyNot ?? base.whyNot,
    productId: extra.productId ?? base.productId,
    vote: extra.vote ?? base.vote,
  };
  // The most recent signal wins if a brand ended up on both sides.
  if (extra.likedBrands.length) {
    const liked = new Set(extra.likedBrands.map((b) => b.toLowerCase()));
    merged.dislikedBrands = merged.dislikedBrands.filter((b) => !liked.has(b.toLowerCase()));
  }
  if (extra.dislikedBrands.length) {
    const disliked = new Set(extra.dislikedBrands.map((b) => b.toLowerCase()));
    merged.likedBrands = merged.likedBrands.filter((b) => !disliked.has(b.toLowerCase()));
  }
  return merged;
}

function applyLearnedToMemory(memory, learned) {
  const next = sanitizeMemory(memory);
  const liked = new Set(next.feedback.likedBrands.map((b) => b.toLowerCase()));
  const disliked = new Set(next.feedback.dislikedBrands.map((b) => b.toLowerCase()));
  for (const brand of learned.likedBrands) {
    if (!liked.has(brand.toLowerCase())) next.feedback.likedBrands.push(brand);
    next.feedback.dislikedBrands = next.feedback.dislikedBrands
      .filter((b) => b.toLowerCase() !== brand.toLowerCase());
  }
  for (const brand of learned.dislikedBrands) {
    if (!disliked.has(brand.toLowerCase())) next.feedback.dislikedBrands.push(brand);
    next.feedback.likedBrands = next.feedback.likedBrands
      .filter((b) => b.toLowerCase() !== brand.toLowerCase());
  }
  if (learned.maxPriceHint !== null) {
    next.feedback.maxPriceHint = next.feedback.maxPriceHint === null
      ? learned.maxPriceHint
      : Math.min(next.feedback.maxPriceHint, learned.maxPriceHint);
  }
  return sanitizeMemory(next);
}

function applyOneFeedback(products, feedback, memory) {
  const copies = products.map((p) => ({ ...p, feedback_rank_reason: null }));
  const vote = isObject(feedback) ? normalizeVote(feedback) : null;
  const targetId = isObject(feedback)
    ? cleanString(feedback.productId ?? feedback.product_id ?? feedback.id, 120)
    : null;
  const targetIndex = targetId
    ? copies.findIndex((p) => productIdOf(p) === targetId)
    : -1;

  if (!vote || targetIndex === -1) {
    return {
      products: copies,
      learned: emptyLearned(),
      explanation: 'No feedback was applied because the product or vote was not recognised.',
      changed: false,
    };
  }

  const target = copies[targetIndex];
  const targetBrand = productBrandOf(target);
  const targetPrice = productPriceOf(target);
  const whyNotRaw = normKey(feedback.whyNot ?? feedback.why_not ?? feedback.reason).replace(/[\s-]+/g, '_');
  const whyNot = vote === 'down' && whyNotLabel(whyNotRaw) ? whyNotRaw : null;

  const learned = emptyLearned();
  learned.productId = targetId;
  learned.vote = vote;
  learned.whyNot = whyNot;

  const scored = copies.map((product, index) => ({ product, index, score: 0 }));
  const sameBrand = (product) =>
    targetBrand && productBrandOf(product)?.toLowerCase() === targetBrand.toLowerCase();

  let explanation;
  if (vote === 'up') {
    scored[targetIndex].score += 100;
    target.feedback_rank_reason = 'You liked this product';
    if (targetBrand) {
      learned.likedBrands = [targetBrand];
      for (const entry of scored) {
        if (entry.index !== targetIndex && sameBrand(entry.product)) {
          entry.score += 25;
          entry.product.feedback_rank_reason = `Same brand you liked (${targetBrand})`;
        }
      }
    }
    explanation = targetBrand
      ? `Moved ${productTitleOf(target)} up and will favour ${targetBrand} in this session.`
      : `Moved ${productTitleOf(target)} up in this session.`;
  } else {
    scored[targetIndex].score -= 100;
    target.feedback_rank_reason = whyNot
      ? `You marked this down: ${whyNotLabel(whyNot).toLowerCase()}`
      : 'You marked this down';

    if (whyNot === 'too_expensive' && targetPrice !== null) {
      learned.maxPriceHint = targetPrice;
      for (const entry of scored) {
        const price = productPriceOf(entry.product);
        if (entry.index !== targetIndex && price !== null && price > targetPrice) {
          entry.score -= 40;
          entry.product.feedback_rank_reason =
            `Above the ${formatINR(targetPrice)} you flagged as too expensive`;
        }
      }
      explanation =
        `Moved ${productTitleOf(target)} down and pushed options pricier than ` +
        `${formatINR(targetPrice)} lower in this session.`;
    } else if (whyNot === 'wrong_brand' && targetBrand) {
      learned.dislikedBrands = [targetBrand];
      for (const entry of scored) {
        if (entry.index !== targetIndex && sameBrand(entry.product)) {
          entry.score -= 40;
          entry.product.feedback_rank_reason = `Same brand you asked to avoid (${targetBrand})`;
        }
      }
      explanation =
        `Moved ${productTitleOf(target)} and other ${targetBrand} options down in this session.`;
    } else {
      // missing_feature / poor_reviews / wrong_size / style / already_own /
      // other: only this product is demoted — one tap is not evidence
      // against its whole brand or price band.
      explanation = whyNot
        ? `Moved ${productTitleOf(target)} down (${whyNotLabel(whyNot).toLowerCase()}). ` +
          'Similar options were not penalised.'
        : `Moved ${productTitleOf(target)} down in this session.`;
    }
  }

  // Consented, previously learned brand preferences also shape the instant
  // re-rank; without consent only this session's feedback counts.
  const cleanMemory = sanitizeMemory(memory);
  if (cleanMemory.consent) {
    const liked = new Set(cleanMemory.feedback.likedBrands.map((b) => b.toLowerCase()));
    const disliked = new Set(cleanMemory.feedback.dislikedBrands.map((b) => b.toLowerCase()));
    for (const entry of scored) {
      const brand = productBrandOf(entry.product)?.toLowerCase();
      if (!brand || entry.index === targetIndex) continue;
      if (liked.has(brand) && entry.score === 0) {
        entry.score += 10;
        entry.product.feedback_rank_reason = 'Brand you liked before';
      } else if (disliked.has(brand) && entry.score === 0) {
        entry.score -= 10;
        entry.product.feedback_rank_reason = 'Brand you disliked before';
      }
    }
  }

  const ranked = [...scored]
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .map((entry) => entry.product);
  const changed = ranked.some((product, index) => product !== copies[index]);
  return { products: ranked, learned, explanation, changed };
}

/**
 * Apply thumbs up/down (with an optional why-not reason) and instantly
 * re-rank a copy of the list. The input array and products are never
 * mutated. What was learned is written into a memory copy only when
 * memory.consent === true; otherwise it is returned as sessionLearned
 * and the returned memory is unchanged.
 */
export function applyFeedback(products, feedback, memory) {
  const list = Array.isArray(products) ? products.filter(isObject) : [];
  const cleanMemory = sanitizeMemory(memory);
  const feedbackItems = Array.isArray(feedback) ? feedback : [feedback];

  let current = list.map((p) => ({ ...p }));
  let learned = emptyLearned();
  const explanations = [];
  for (const item of feedbackItems) {
    const result = applyOneFeedback(current, item, cleanMemory);
    current = result.products;
    learned = mergeLearned(learned, result.learned);
    if (result.learned.vote) explanations.push(result.explanation);
    else if (feedbackItems.length === 1) explanations.push(result.explanation);
  }

  const initialIds = list.map((p) => productIdOf(p));
  const changed = current.some((p, index) => productIdOf(p) !== initialIds[index]);
  const appliedToMemory = cleanMemory.consent && learned.vote !== null;
  const nextMemory = appliedToMemory
    ? applyLearnedToMemory(cleanMemory, learned)
    : cleanMemory;

  let explanation = explanations.join(' ') ||
    'No feedback was applied because the product or vote was not recognised.';
  if (learned.vote) {
    explanation += appliedToMemory
      ? ' Saved to your preferences.'
      : ' Not saved across sessions without your consent.';
  }

  return {
    products: current,
    learned,
    sessionLearned: appliedToMemory ? null : learned,
    memory: nextMemory,
    appliedToMemory,
    explanation,
    changed,
    orderChanged: changed,
  };
}

// ---------------------------------------------------------------------------
// Opt-in personal ranking with bounded, explainable boosts
// ---------------------------------------------------------------------------

export const PERSONAL_BOOST_CAP = 30;

function sizeMatches(product, size) {
  const wanted = normKey(size).replace(/\s+/g, '');
  if (!wanted) return false;
  const candidates = [];
  if (typeof product.size === 'string') candidates.push(product.size);
  if (Array.isArray(product.sizes)) candidates.push(...product.sizes.filter((s) => typeof s === 'string'));
  if (Array.isArray(product.variants)) {
    for (const variant of product.variants) {
      if (isObject(variant) && typeof variant.size === 'string') candidates.push(variant.size);
    }
  }
  if (candidates.some((c) => normKey(c).replace(/\s+/g, '') === wanted)) return true;
  const title = normKey(product.title ?? product.name);
  return new RegExp(`(^|[^a-z0-9])${wanted.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}([^a-z0-9]|$)`).test(
    title.replace(/\s+/g, ''),
  );
}

function phraseMatches(text, phrase) {
  const needle = normKey(phrase);
  if (!needle) return false;
  if (text.includes(needle)) return true;
  const tokens = needle.split(/[^a-z0-9]+/).filter((t) => t.length > 2);
  return tokens.length > 0 && tokens.every((token) => text.includes(token));
}

/**
 * Re-rank with saved preferences — only when the user consented to memory
 * AND opted into personal ranking. Boosts are bounded (total clamped to
 * ±PERSONAL_BOOST_CAP) and every product carries its reasons. When off,
 * the order is returned unchanged with an explanation saying so.
 */
export function personalRank(products, memory) {
  const list = Array.isArray(products) ? products.filter(isObject) : [];
  const clean = sanitizeMemory(memory);
  const copies = list.map((p) => ({ ...p, personal_boost: 0, personal_rank_reasons: [] }));

  if (!clean.consent || !clean.personalRanking) {
    return {
      products: copies,
      applied: false,
      changed: false,
      explanation: !clean.consent
        ? 'Personal ranking is off: no consent to use saved preferences.'
        : 'Personal ranking is off: it has not been opted into.',
    };
  }

  const preferred = new Set(clean.brands.map((b) => b.toLowerCase()));
  const excluded = new Set(clean.excludedBrands.map((b) => b.toLowerCase()));
  const liked = new Set(clean.feedback.likedBrands.map((b) => b.toLowerCase()));
  const disliked = new Set(clean.feedback.dislikedBrands.map((b) => b.toLowerCase()));

  const scored = copies.map((product, index) => {
    const reasons = [];
    let boost = 0;
    const brand = productBrandOf(product);
    const brandKey = brand?.toLowerCase();
    const price = productPriceOf(product);
    const text = productText(product);

    if (brandKey && excluded.has(brandKey)) {
      boost -= 25;
      reasons.push(`Brand you asked to exclude (${brand})`);
    } else if (brandKey && preferred.has(brandKey)) {
      boost += 12;
      reasons.push(`Matches your saved brand (${brand})`);
    }
    if (brandKey && liked.has(brandKey)) {
      boost += 10;
      reasons.push(`Brand you liked before (${brand})`);
    }
    if (brandKey && disliked.has(brandKey)) {
      boost -= 15;
      reasons.push(`Brand you disliked before (${brand})`);
    }
    if (clean.budget !== null && price !== null) {
      if (price <= clean.budget) {
        boost += 8;
        reasons.push(`Within your saved budget (${formatINR(clean.budget)})`);
      } else {
        boost -= 10;
        reasons.push(`Over your saved budget (${formatINR(clean.budget)})`);
      }
    }
    const hint = clean.feedback.maxPriceHint;
    if (hint !== null && price !== null && price > hint) {
      boost -= 6;
      reasons.push(`Above the ${formatINR(hint)} you flagged as too expensive`);
    }
    if (clean.size && sizeMatches(product, clean.size)) {
      boost += 6;
      reasons.push(`Available in your saved size (${clean.size})`);
    }
    if (clean.useCase && phraseMatches(text, clean.useCase)) {
      boost += 6;
      reasons.push(`Fits your use case (${clean.useCase})`);
    }
    let priorityBoost = 0;
    for (const priority of clean.priorities) {
      if (priorityBoost >= 9) break;
      if (phraseMatches(text, priority)) {
        priorityBoost += 3;
        reasons.push(`Matches your priority: ${priority}`);
      }
    }
    boost += priorityBoost;

    product.personal_boost = Math.max(-PERSONAL_BOOST_CAP, Math.min(PERSONAL_BOOST_CAP, boost));
    product.personal_rank_reasons = reasons;
    return { product, index };
  });

  const ranked = [...scored]
    .sort((a, b) => b.product.personal_boost - a.product.personal_boost || a.index - b.index)
    .map((entry) => entry.product);
  const changed = ranked.some((product, index) => product !== copies[index]);
  return {
    products: ranked,
    applied: true,
    changed,
    explanation: changed
      ? 'Order adjusted using your saved preferences; each product lists why.'
      : 'Your saved preferences did not change this order.',
  };
}

// ---------------------------------------------------------------------------
// Retailer status rows — honest labels, never a live claim
// ---------------------------------------------------------------------------

const RETAILER_STATUS_LABELS = {
  blocked: 'Blocked — no authorized live feed',
  forbidden: 'Blocked — access not authorized',
  unauthorized: 'Blocked — access not authorized',
  captcha: 'Blocked — retailer requires a human check',
  rate_limited: 'Rate limited — not checked live',
  timeout: 'Timed out — not checked live',
  error: 'Check failed — not verified live',
  unavailable: 'Unavailable — not verified live',
  not_configured: 'Not configured — no authorized feed',
  disabled: 'Disabled — no authorized feed',
  unsupported: 'Not supported — no authorized feed',
  no_feed: 'No authorized feed',
  recorded_only: 'Recorded data only — live offers not verified',
  dataset: 'Recorded data only — live offers not verified',
  stale: 'Recorded data may be stale — live offers not verified',
  // Even a backend claim of "live"/"ok" is reported cautiously: this layer
  // cannot verify a live offer, so it never repeats the claim as fact.
  live: 'Reported available — not verified live here',
  ok: 'Reported available — not verified live here',
  available: 'Reported available — not verified live here',
  connected: 'Reported connected — not verified live here',
  unknown: 'Status unknown — not verified live',
};

function normalizeRetailerStatus(raw) {
  const key = normKey(raw).replace(/[\s-]+/g, '_');
  if (key in RETAILER_STATUS_LABELS) return key;
  if (key.includes('rate')) return 'rate_limited';
  if (key.includes('captcha') || key.includes('human')) return 'captcha';
  if (key.includes('block')) return 'blocked';
  if (key.includes('auth') || key.includes('forbidden') || key.includes('403')) return 'unauthorized';
  if (key.includes('timeout') || key.includes('timed_out')) return 'timeout';
  if (key.includes('record') || key.includes('dataset') || key.includes('historical')) return 'recorded_only';
  if (key.includes('stale') || key.includes('old')) return 'stale';
  if (key.includes('error') || key.includes('fail')) return 'error';
  if (key.includes('unavailable') || key.includes('down')) return 'unavailable';
  return 'unknown';
}

const BLOCKED_STATUSES = new Set([
  'blocked', 'forbidden', 'unauthorized', 'captcha', 'rate_limited', 'timeout',
  'error', 'unavailable', 'not_configured', 'disabled', 'unsupported', 'no_feed',
]);

/**
 * Normalize backend retailer-status payloads (array, {retailers:[...]},
 * {retailer_status:{name:status|{...}}}) into UI rows. Every row carries
 * live:false / canClaimLive:false — this layer never claims live offers.
 */
export function retailerStatusRows(payload) {
  let entries = [];
  if (Array.isArray(payload)) entries = payload;
  else if (isObject(payload)) {
    const list = payload.retailers ?? payload.statuses ?? payload.retailer_statuses ?? payload.rows;
    if (Array.isArray(list)) entries = list;
    else {
      const map = payload.retailer_status ?? payload.retailerStatus ?? payload;
      if (isObject(map)) {
        entries = Object.entries(map)
          .filter(([, value]) => typeof value === 'string' || isObject(value))
          .map(([retailer, value]) =>
            isObject(value) ? { retailer, ...value } : { retailer, status: value });
      }
    }
  }

  const seen = new Set();
  const rows = [];
  for (const entry of entries) {
    if (!isObject(entry)) continue;
    const retailer = cleanString(entry.retailer ?? entry.name ?? entry.source ?? entry.id, 60);
    if (!retailer) continue;
    const key = retailer.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    const status = normalizeRetailerStatus(entry.status ?? entry.state ?? entry.health);
    rows.push({
      retailer,
      label: retailer,
      status,
      statusLabel: RETAILER_STATUS_LABELS[status],
      detail: cleanString(entry.detail ?? entry.message ?? entry.reason, 160),
      blocked: BLOCKED_STATUSES.has(status),
      live: false,
      isLive: false,
      canClaimLive: false,
      checkedAt: cleanString(entry.checked_at ?? entry.checkedAt ?? entry.last_checked, 40),
    });
  }
  return rows;
}

// ---------------------------------------------------------------------------
// Review evidence honesty
// ---------------------------------------------------------------------------

export const REVIEW_EVIDENCE_THRESHOLDS = Object.freeze({
  minAnalyzed: 5,
  minSources: 2,
  strongAnalyzed: 20,
  strongSources: 3,
});

/**
 * Label review evidence. Below 5 analyzed reviews or fewer than 2 sources
 * the evidence is insufficient — review "bundles" alone never count as
 * analyzed evidence.
 */
export function reviewEvidenceLabel(input) {
  const raw = isObject(input) ? input : {};
  const toCount = (value) => {
    if (Array.isArray(value)) return value.length;
    const num = Number(value);
    return Number.isFinite(num) && num > 0 ? Math.floor(num) : 0;
  };
  const analyzed = toCount(raw.analyzed ?? raw.analyzed_count ?? raw.analyzedCount ?? raw.review_count);
  const sourceCount = toCount(raw.sourceCount ?? raw.source_count ?? raw.sources);
  const bundleCount = toCount(raw.bundles ?? raw.bundle_count ?? raw.bundleCount);
  const { minAnalyzed, minSources, strongAnalyzed, strongSources } = REVIEW_EVIDENCE_THRESHOLDS;

  if (analyzed < minAnalyzed || sourceCount < minSources) {
    return {
      level: 'insufficient',
      label: 'Insufficient review evidence',
      sufficient: false,
      analyzed,
      sourceCount,
      bundleCount,
      detail:
        `Only ${analyzed} analyzed review(s) from ${sourceCount} source(s); ` +
        `at least ${minAnalyzed} analyzed reviews from ${minSources} sources are needed ` +
        'before review claims are made. Bundles alone do not count as analyzed evidence.',
    };
  }
  if (analyzed < strongAnalyzed || sourceCount < strongSources) {
    return {
      level: 'limited',
      label: 'Limited review evidence',
      sufficient: true,
      analyzed,
      sourceCount,
      bundleCount,
      detail: `Based on ${analyzed} analyzed reviews from ${sourceCount} sources; treat conclusions as directional.`,
    };
  }
  return {
    level: 'available',
    label: 'Review evidence available',
    sufficient: true,
    analyzed,
    sourceCount,
    bundleCount,
    detail: `Based on ${analyzed} analyzed reviews from ${sourceCount} sources.`,
  };
}

// ---------------------------------------------------------------------------
// Voice transcript confidence (Hindi / Telugu / Hinglish aware)
// ---------------------------------------------------------------------------

const DEVANAGARI = /[\u0900-\u097F]/;
const TELUGU_SCRIPT = /[\u0C00-\u0C7F]/;
const ROMAN_HINDI_WORDS = new Set([
  'chahiye', 'mujhe', 'mera', 'meri', 'ke', 'liye', 'wala', 'wali', 'hai', 'hain',
  'nahi', 'sasta', 'sasti', 'dikhao', 'batao', 'kitna', 'kitne', 'acha', 'accha',
  'bhai', 'yaar', 'kuch', 'koi', 'aur', 'mein', 'par', 'bhi', 'hazaar', 'lakh',
  'rupaye', 'paise', 'lena', 'khareedna', 'dhundho', 'milega', 'chahie',
]);
const ROMAN_TELUGU_WORDS = new Set([
  'kavali', 'naaku', 'naku', 'cheppandi', 'choopinchandi', 'chupinchandi',
  'entha', 'bagundi', 'konali', 'konukovali', 'manchi', 'cheppu', 'choodu',
  'undi', 'ledu', 'kaadu', 'avunu', 'meeru', 'nenu', 'velu', 'dabbulu',
]);
const KNOWN_BRAND_TOKENS = new Set([
  'samsung', 'apple', 'iphone', 'xiaomi', 'redmi', 'realme', 'oneplus', 'vivo',
  'oppo', 'nike', 'adidas', 'puma', 'sony', 'lg', 'boat', 'noise', 'hp', 'dell',
  'lenovo', 'asus', 'acer', 'zara', 'myntra', 'amazon', 'flipkart',
]);
const NUMBER_WORDS = /\b(hazaar|thousand|lakh|crore|rupees?|rupaye|price|budget|under|below)\b|₹|\d/;

function normalizeLanguageCode(language) {
  const key = normKey(language).replace('_', '-');
  if (!key) return null;
  if (key.startsWith('hi')) return 'hi';
  if (key.startsWith('te')) return 'te';
  if (key.startsWith('en')) return 'en';
  if (key.includes('hinglish')) return 'hinglish';
  return key.slice(0, 12);
}

function normalizeConfidence(value) {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') return null;
  const num = Number(value);
  if (!Number.isFinite(num) || num < 0) return null;
  if (num <= 1) return num;
  if (num <= 100) return num / 100;
  return null;
}

/**
 * Assess a speech transcript before it is sent. Confirmation is ALWAYS
 * required (review-before-send), whatever the confidence band. Detects
 * Devanagari/Telugu script and roman Hindi (Hinglish) / roman Telugu hints,
 * and warns specifically about numbers and brand names at lower confidence.
 */
export function voiceConfidence(input) {
  const raw = isObject(input) ? input : {};
  const transcript = typeof raw.transcript === 'string' ? raw.transcript.trim().slice(0, 500) : '';
  const confidence = normalizeConfidence(raw.confidence);
  const providedLanguage = normalizeLanguageCode(raw.language);
  const alternatives = (Array.isArray(raw.alternatives) ? raw.alternatives : [])
    .map((alt) => (isObject(alt) ? cleanString(alt.transcript ?? alt.text, 200) : cleanString(alt, 200)))
    .filter(Boolean)
    .slice(0, 5);

  const hasDevanagari = DEVANAGARI.test(transcript);
  const hasTelugu = TELUGU_SCRIPT.test(transcript);
  const hasLatin = /[a-zA-Z]/.test(transcript);
  const script = hasDevanagari && hasTelugu
    ? 'mixed'
    : hasDevanagari ? 'devanagari'
    : hasTelugu ? 'telugu'
    : hasLatin ? 'latin'
    : 'none';

  const words = transcript.toLowerCase().split(/[^a-z]+/).filter(Boolean);
  const hindiHits = words.filter((w) => ROMAN_HINDI_WORDS.has(w)).length;
  const teluguHits = words.filter((w) => ROMAN_TELUGU_WORDS.has(w)).length;

  let suggestedLanguage = providedLanguage ?? 'en';
  if (hasTelugu && !hasDevanagari) suggestedLanguage = 'te';
  else if (hasDevanagari && !hasTelugu) suggestedLanguage = hasLatin ? 'hinglish' : 'hi';
  else if (teluguHits >= 1 && teluguHits > hindiHits) suggestedLanguage = 'te';
  else if (hindiHits >= 2 || (hindiHits === 1 && words.length <= 6)) suggestedLanguage = 'hinglish';
  else if (hasLatin && words.length) suggestedLanguage = providedLanguage === 'hi' ? 'hinglish' : (providedLanguage ?? 'en');

  const band = confidence === null
    ? 'unknown'
    : confidence >= 0.85 ? 'high'
    : confidence >= 0.65 ? 'medium'
    : 'low';

  const warnings = [];
  if (!transcript) warnings.push('No speech was transcribed; please type or try again.');
  if (band === 'unknown' && transcript) {
    warnings.push('Transcription confidence is unknown; please review the text carefully.');
  } else if (band === 'low') {
    warnings.push('Low transcription confidence; please check the whole message before sending.');
  } else if (band === 'medium') {
    warnings.push('Medium transcription confidence; please review before sending.');
  }
  if (transcript && band !== 'high' && NUMBER_WORDS.test(transcript.toLowerCase())) {
    warnings.push('Check numbers, prices and budget amounts — they are easy to mishear.');
  }
  const brandMentioned = words.some((w) => KNOWN_BRAND_TOKENS.has(w)) ||
    /\s[A-Z][a-z]{2,}/.test(transcript);
  if (transcript && band !== 'high' && brandMentioned) {
    warnings.push('Check brand and model names — they are easy to mishear.');
  }
  if (script === 'mixed') warnings.push('Mixed scripts detected; please confirm the language and wording.');
  if (providedLanguage && transcript &&
      ((providedLanguage === 'hi' && suggestedLanguage === 'te') ||
       (providedLanguage === 'te' && (suggestedLanguage === 'hi' || suggestedLanguage === 'hinglish')))) {
    warnings.push('Detected language differs from the selected language; please confirm.');
  }
  if (alternatives.length && transcript &&
      !alternatives.some((alt) => alt.toLowerCase() === transcript.toLowerCase())) {
    warnings.push('Other transcriptions were possible; the shown text may not be what you said.');
  }

  return {
    transcript,
    confidence,
    band,
    script,
    suggestedLanguage,
    detectedLanguage: suggestedLanguage,
    providedLanguage,
    // Review-before-send is unconditional: voice input is never auto-sent.
    confirmationRequired: true,
    requiresConfirmation: true,
    canSendWithoutReview: false,
    warnings,
    alternatives,
  };
}

// ---------------------------------------------------------------------------
// Image match confidence — never an exact-match claim
// ---------------------------------------------------------------------------

const IMAGE_BANDS = ['unknown', 'very_low', 'low', 'medium', 'high'];
const IMAGE_LABELS = {
  high: 'Strong visual similarity — not a guaranteed exact match',
  medium: 'Possible visual match — please compare details',
  low: 'Weak visual similarity — treat as inspiration only',
  very_low: 'Very weak visual similarity — likely a different product',
  unknown: 'Image match confidence unavailable — not an exact match',
};

/**
 * Band an image-search score. Accepts (score, model, margin) or a single
 * object {score, model, margin}. A narrow margin over the next candidate
 * downgrades the band. exactMatchClaimed is always false.
 */
export function imageConfidence(scoreOrInput, modelArg, marginArg) {
  const raw = isObject(scoreOrInput) ? scoreOrInput : {};
  const score = normalizeConfidence(isObject(scoreOrInput) ? (raw.score ?? raw.confidence) : scoreOrInput);
  const model = cleanString(isObject(scoreOrInput) ? raw.model : modelArg, 80);
  let margin = isObject(scoreOrInput) ? (raw.margin ?? null) : (marginArg ?? null);
  if (margin === null && isObject(scoreOrInput) &&
      Number.isFinite(Number(raw.topScore)) && Number.isFinite(Number(raw.secondScore))) {
    margin = Number(raw.topScore) - Number(raw.secondScore);
  }
  margin = margin === null || margin === undefined ? null : normalizeConfidence(margin);

  let band = score === null
    ? 'unknown'
    : score >= 0.85 ? 'high'
    : score >= 0.65 ? 'medium'
    : score >= 0.4 ? 'low'
    : 'very_low';

  const warnings = [];
  if (band !== 'unknown' && margin !== null && margin < 0.08) {
    const downgrade = margin < 0.03 ? 2 : 1;
    const index = Math.max(1, IMAGE_BANDS.indexOf(band) - downgrade);
    band = IMAGE_BANDS[index];
    warnings.push('Another candidate scored almost as highly; the match is ambiguous.');
  }
  if (score === null) warnings.push('No usable similarity score was provided.');

  return {
    band,
    label: IMAGE_LABELS[band],
    score,
    model,
    margin,
    exactMatchClaimed: false,
    warnings,
  };
}

// ---------------------------------------------------------------------------
// Price / stock watches — alerts only from authorized live offers
// ---------------------------------------------------------------------------

const WATCH_KINDS = new Set(['price_drop', 'back_in_stock', 'any']);

function normalizeWatchKind(value) {
  const key = normKey(value).replace(/[\s-]+/g, '_');
  if (['price', 'price_drop', 'drop', 'target_price'].includes(key)) return 'price_drop';
  if (['stock', 'back_in_stock', 'restock', 'availability'].includes(key)) return 'back_in_stock';
  if (key === 'any' || key === 'both') return 'any';
  return null;
}

/** Normalize a watch list: valid product ids only, de-duplicated, capped. */
export function sanitizeWatches(raw) {
  const list = Array.isArray(raw) ? raw : [];
  const seen = new Set();
  const watches = [];
  for (const entry of list) {
    if (!isObject(entry)) continue;
    const productId = cleanString(entry.productId ?? entry.product_id ?? entry.id, 120);
    // A watch id like "watch:<productId>:<kind>" is not itself a product id.
    const resolvedProductId = productId && productId.startsWith('watch:')
      ? cleanString(entry.productId ?? entry.product_id, 120)
      : productId;
    if (!resolvedProductId) continue;
    const kind = normalizeWatchKind(entry.kind ?? entry.type) ?? 'price_drop';
    const dedupeKey = `${resolvedProductId}:${kind}`;
    if (seen.has(dedupeKey)) continue;
    seen.add(dedupeKey);
    watches.push({
      id: cleanString(entry.watchId, 160) ?? `watch:${resolvedProductId}:${kind}`,
      productId: resolvedProductId,
      title: cleanString(entry.display_title ?? parseProductTitle(entry.title ?? entry.name).displayTitle, 120),
      brand: cleanString(entry.brand, 60),
      kind,
      targetPrice: cleanPositiveNumber(entry.targetPrice ?? entry.target_price),
      baselineInStock: typeof entry.baselineInStock === 'boolean' ? entry.baselineInStock : null,
      createdAt: cleanString(entry.createdAt ?? entry.created_at, 40),
    });
    if (watches.length >= 50) break;
  }
  return watches;
}

/**
 * Add (or update) a watch. Requires explicit alerts consent — without it
 * nothing is added. Returns {watches, watch, added, updated, status, explanation}.
 */
export function addWatch(watches, product, options = {}) {
  const current = sanitizeWatches(watches);
  const opts = isObject(options) ? options : {};
  if (opts.consent !== true) {
    return {
      watches: current,
      watch: null,
      added: false,
      updated: false,
      status: 'blocked_no_consent',
      explanation: 'Price and stock alerts need your consent before a watch can be created.',
    };
  }
  const productId = productIdOf(product) ?? cleanString(opts.productId ?? opts.product_id, 120);
  if (!productId) {
    return {
      watches: current,
      watch: null,
      added: false,
      updated: false,
      status: 'invalid_product',
      explanation: 'That product could not be identified, so no watch was created.',
    };
  }
  const kind = normalizeWatchKind(opts.kind ?? opts.type) ?? 'price_drop';
  const targetPrice = cleanPositiveNumber(opts.targetPrice ?? opts.target_price) ??
    (kind === 'price_drop' ? productPriceOf(product) : null);
  const watch = {
    id: `watch:${productId}:${kind}`,
    productId,
    title: productTitleOf(product) === 'that product' ? null : productTitleOf(product),
    brand: productBrandOf(product),
    kind,
    targetPrice,
    baselineInStock: typeof opts.baselineInStock === 'boolean'
      ? opts.baselineInStock
      : typeof product?.in_stock === 'boolean' ? product.in_stock
      : typeof product?.inStock === 'boolean' ? product.inStock
      : null,
    createdAt: cleanString(opts.now ?? opts.createdAt, 40) ??
      (opts.now instanceof Date ? opts.now.toISOString() : null),
  };
  const existingIndex = current.findIndex((w) => w.id === watch.id);
  if (existingIndex !== -1) {
    const next = [...current];
    next[existingIndex] = { ...current[existingIndex], ...watch, createdAt: current[existingIndex].createdAt };
    return {
      watches: next,
      watch: next[existingIndex],
      added: false,
      updated: true,
      status: 'updated',
      explanation: 'Existing watch updated.',
    };
  }
  return {
    watches: [...current, watch].slice(0, 50),
    watch,
    added: true,
    updated: false,
    status: 'watching',
    explanation: kind === 'back_in_stock'
      ? 'We will alert you if an authorized live feed shows this back in stock.'
      : 'We will alert you if an authorized live feed shows this at or below your target price.',
  };
}

/** Remove a watch by watch id or product id. Returns {watches, removed}. */
export function removeWatch(watches, idOrProductId) {
  const current = sanitizeWatches(watches);
  const key = cleanString(idOrProductId, 160);
  if (!key) return { watches: current, removed: false };
  const next = current.filter((w) => w.id !== key && w.productId !== key);
  return { watches: next, removed: next.length !== current.length };
}

function normalizeOffers(offers) {
  let list = [];
  if (Array.isArray(offers)) list = offers;
  else if (isObject(offers)) {
    list = Object.entries(offers).flatMap(([productId, value]) =>
      (Array.isArray(value) ? value : [value]).map((offer) =>
        isObject(offer) ? { productId, ...offer } : null));
  }
  return list.filter(isObject).map((offer) => ({
    productId: cleanString(offer.productId ?? offer.product_id ?? offer.id, 120),
    price: cleanPositiveNumber(offer.price ?? offer.current_price),
    inStock: typeof offer.inStock === 'boolean' ? offer.inStock
      : typeof offer.in_stock === 'boolean' ? offer.in_stock
      : typeof offer.available === 'boolean' ? offer.available
      : null,
    // Both flags must be explicitly true; recorded/dataset offers never alert.
    authorized: offer.authorized === true || offer.authorised === true,
    live: offer.live === true || offer.is_live === true || offer.live_price === true,
    retailer: cleanString(offer.retailer ?? offer.source ?? offer.seller, 60),
    checkedAt: cleanString(offer.checked_at ?? offer.checkedAt, 40),
  })).filter((offer) => offer.productId);
}

/**
 * Evaluate watches against offers. An alert fires ONLY with consent and an
 * explicitly authorized + live offer meeting the condition. Everything
 * else reports blocked_no_authorized_feed (or blocked_no_consent) with an
 * empty alerts list — notifications are never fabricated.
 */
export function evaluateWatches(watches, offers, options = {}) {
  const current = sanitizeWatches(watches);
  const opts = isObject(options) ? options : {};
  const normalizedOffers = normalizeOffers(offers);

  if (opts.consent !== true) {
    return {
      status: 'blocked_no_consent',
      alerts: [],
      results: current.map((watch) => ({
        watchId: watch.id,
        productId: watch.productId,
        kind: watch.kind,
        status: 'blocked_no_consent',
        alert: false,
        offerPrice: null,
        targetPrice: watch.targetPrice,
      })),
      explanation: 'Alerts are off because consent has not been given; nothing was checked or sent.',
    };
  }

  const alerts = [];
  const results = current.map((watch) => {
    const usable = normalizedOffers.filter(
      (offer) => offer.productId === watch.productId && offer.authorized && offer.live,
    );
    const base = {
      watchId: watch.id,
      productId: watch.productId,
      kind: watch.kind,
      alert: false,
      offerPrice: null,
      targetPrice: watch.targetPrice,
    };
    if (!usable.length) {
      return { ...base, status: 'blocked_no_authorized_feed' };
    }
    const priced = usable.filter((offer) => offer.price !== null);
    const cheapest = priced.length
      ? priced.reduce((min, offer) => (offer.price < min.price ? offer : min))
      : null;
    base.offerPrice = cheapest?.price ?? null;

    const wantsPrice = watch.kind === 'price_drop' || watch.kind === 'any';
    const wantsStock = watch.kind === 'back_in_stock' || watch.kind === 'any';

    if (wantsPrice && watch.targetPrice === null && watch.kind === 'price_drop') {
      return { ...base, status: 'needs_target_price' };
    }
    if (wantsPrice && watch.targetPrice !== null && cheapest && cheapest.price <= watch.targetPrice) {
      alerts.push({
        watchId: watch.id,
        productId: watch.productId,
        kind: watch.kind,
        type: 'price_drop',
        price: cheapest.price,
        targetPrice: watch.targetPrice,
        retailer: cheapest.retailer,
        checkedAt: cheapest.checkedAt,
        message:
          `${watch.title ?? 'A watched product'} is ${formatINR(cheapest.price)}` +
          `${cheapest.retailer ? ` at ${cheapest.retailer}` : ''}, at or below your ` +
          `${formatINR(watch.targetPrice)} target (authorized live offer).`,
      });
      return { ...base, status: 'triggered_price_drop', alert: true };
    }
    const inStockOffer = usable.find((offer) => offer.inStock === true);
    if (wantsStock && inStockOffer && watch.baselineInStock !== true) {
      alerts.push({
        watchId: watch.id,
        productId: watch.productId,
        kind: watch.kind,
        type: 'back_in_stock',
        price: inStockOffer.price,
        targetPrice: watch.targetPrice,
        retailer: inStockOffer.retailer,
        checkedAt: inStockOffer.checkedAt,
        message:
          `${watch.title ?? 'A watched product'} is back in stock` +
          `${inStockOffer.retailer ? ` at ${inStockOffer.retailer}` : ''} (authorized live offer).`,
      });
      return { ...base, status: 'triggered_back_in_stock', alert: true, offerPrice: inStockOffer.price };
    }
    return { ...base, status: 'watching' };
  });

  const status = alerts.length
    ? 'alerts_triggered'
    : results.length && results.every((r) => r.status === 'blocked_no_authorized_feed')
      ? 'blocked_no_authorized_feed'
      : results.length ? 'watching' : 'no_watches';
  return {
    status,
    alerts,
    results,
    explanation: alerts.length
      ? `${alerts.length} alert(s) triggered by authorized live offers.`
      : status === 'blocked_no_authorized_feed'
        ? 'No authorized live feed is available for these watches, so no alert can be sent yet.'
        : 'No watch condition has been met yet.',
  };
}

// ---------------------------------------------------------------------------
// Streaming status + cache freshness
// ---------------------------------------------------------------------------

const STREAM_LABELS = {
  queued: 'Queued…',
  connecting: 'Connecting…',
  understanding: 'Understanding your request…',
  thinking: 'Thinking…',
  searching: 'Searching the catalog…',
  fetching: 'Fetching product details…',
  comparing: 'Comparing options…',
  ranking: 'Ranking the best matches…',
  streaming: 'Writing your answer…',
  token: 'Writing your answer…',
  partial: 'Writing your answer…',
  cache_hit: 'Showing cached results — they may not be current',
  cached: 'Showing cached results — they may not be current',
  done: 'Done',
  complete: 'Done',
  completed: 'Done',
  error: 'Something went wrong — please try again',
  timeout: 'This is taking too long — please try again',
  cancelled: 'Cancelled',
  canceled: 'Cancelled',
};

/** Human label for a stream event (string or {type|status|stage}). Never claims live retailer checks. */
export function streamStatusLabel(event) {
  const raw = isObject(event) ? (event.type ?? event.status ?? event.stage) : event;
  const key = normKey(raw).replace(/[\s-]+/g, '_');
  return STREAM_LABELS[key] ?? 'Working…';
}

export const INSTANT_STATUS_STEPS = Object.freeze([
  Object.freeze({ id: 'understanding', label: 'Understanding your request' }),
  Object.freeze({ id: 'searching', label: 'Searching the catalog' }),
  Object.freeze({ id: 'comparing', label: 'Comparing options' }),
  Object.freeze({ id: 'ranking', label: 'Ranking the best matches' }),
]);

/**
 * Instant perceived-progress steps to render immediately on send.
 * Pass the current step id to mark earlier steps done; with no argument
 * the first step is current and the rest are pending.
 */
export function instantStatusSteps(currentStepId) {
  const currentIndex = Math.max(
    0,
    INSTANT_STATUS_STEPS.findIndex((step) => step.id === currentStepId),
  );
  return INSTANT_STATUS_STEPS.map((step, index) => ({
    ...step,
    status: index < currentIndex ? 'done' : index === currentIndex ? 'current' : 'pending',
  }));
}

const toEpochMs = (value) => {
  if (value instanceof Date) return value.getTime();
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string') {
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
};

/**
 * Is a cache entry fresh? `entry` may be a timestamp or
 * {cachedAt|timestamp|storedAt, ttlMs?, expiresAt?}; `ttl` is in
 * milliseconds (default: entry.ttlMs, else 5 minutes). A small clock-skew
 * allowance (5s) applies; entries from the future beyond that are not fresh.
 */
export function isCacheFresh(entry, now = Date.now(), ttl) {
  const nowMs = toEpochMs(now);
  if (nowMs === null) return false;
  if (isObject(entry) && entry.expiresAt !== undefined) {
    const expiresMs = toEpochMs(entry.expiresAt);
    return expiresMs !== null && nowMs < expiresMs;
  }
  const cachedMs = isObject(entry)
    ? toEpochMs(entry.cachedAt ?? entry.timestamp ?? entry.storedAt ?? entry.cached_at)
    : toEpochMs(entry);
  if (cachedMs === null) return false;
  const ttlMs = Number.isFinite(Number(ttl)) && Number(ttl) > 0
    ? Number(ttl)
    : isObject(entry) && Number.isFinite(Number(entry.ttlMs)) && Number(entry.ttlMs) > 0
      ? Number(entry.ttlMs)
      : 5 * 60 * 1000;
  const age = nowMs - cachedMs;
  return age >= -5000 && age < ttlMs;
}
