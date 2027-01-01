import test from 'node:test';
import assert from 'node:assert/strict';
import {
  sanitizeMemory, memoryForChat, memorySummary, deleteMemoryField, clearMemory,
  createMemoryStore, nextClarification, WHY_NOT_REASONS, applyFeedback,
  personalRank, PERSONAL_BOOST_CAP, retailerStatusRows, reviewEvidenceLabel,
  voiceConfidence, imageConfidence, sanitizeWatches, addWatch, removeWatch,
  evaluateWatches, streamStatusLabel, instantStatusSteps, isCacheFresh,
} from '../chatbot-experience.js';

const ids = (products) => products.map((p) => p.id);

// --- Memory: sanitize / consent gate / summary / delete / clear -------------

test('sanitizeMemory drops invalid values and caps lists', () => {
  const m = sanitizeMemory({
    consent: 'yes', personalRanking: 1, budget: -500, brand: '  Nike  ',
    size: ' UK 9 ', use_case: ' running ',
    priorities: ['battery', 'Battery', '', 'camera', 'display', 'weight', 'price', 'extra', 'overflow'],
    excluded_brands: ['Puma', 'puma'],
    feedback: { likedBrands: ['Nike', 'Adidas'], dislikedBrands: ['adidas'], maxPriceHint: '₹20,000' },
    hacker: 'field',
  });
  assert.equal(m.consent, false); // only literal true counts
  assert.equal(m.personalRanking, false);
  assert.equal(m.budget, null);
  assert.equal(m.brand, 'Nike');
  assert.deepEqual(m.brands, ['Nike']);
  assert.equal(m.size, 'UK 9');
  assert.equal(m.useCase, 'running');
  assert.equal(m.priorities.length, 6);
  assert.deepEqual(m.excludedBrands, ['Puma']);
  assert.deepEqual(m.feedback.likedBrands, ['Nike']); // disliked wins over liked
  assert.deepEqual(m.feedback.dislikedBrands, ['adidas']);
  assert.equal(m.feedback.maxPriceHint, 20000);
  assert.equal('hacker' in m, false);
});

test('sanitizeMemory handles garbage and excluded brand beats preferred brand', () => {
  assert.deepEqual(sanitizeMemory(null), clearMemory());
  assert.deepEqual(sanitizeMemory('nope'), clearMemory());
  const m = sanitizeMemory({ brand: 'Nike', brands: ['Nike', 'Adidas'], excludedBrands: ['nike'] });
  assert.deepEqual(m.brands, ['Adidas']);
  assert.equal(m.brand, 'Adidas');
  assert.equal(sanitizeMemory({ budget: { max: 50000 } }).budget, 50000);
  assert.equal(sanitizeMemory({ budget: 999_999_999 }).budget, 10_000_000); // capped
});

test('memoryForChat returns {} without consent, draft preserved by sanitize', () => {
  const draft = { consent: false, budget: 30000, brand: 'Sony', size: 'UK 9' };
  assert.equal(sanitizeMemory(draft).budget, 30000); // draft kept for UI
  assert.deepEqual(memoryForChat(draft), {});
  assert.deepEqual(memoryForChat(null), {});
  const allowed = memoryForChat({ ...draft, consent: true });
  assert.equal(allowed.budget, 30000);
  assert.equal(allowed.brand, 'Sony');
});

test('memorySummary shows visible rows only for set fields', () => {
  const rows = memorySummary({
    consent: true, budget: 50000, brands: ['Nike', 'Adidas'], size: 'UK 9',
    useCase: 'running', priorities: ['comfort', 'grip'], excludedBrands: ['Puma'],
  });
  assert.deepEqual(rows.map((r) => r.field),
    ['budget', 'brand', 'size', 'useCase', 'priorities', 'excludedBrands']);
  assert.match(rows[0].value, /50,000/);
  assert.equal(rows[1].value, 'Nike, Adidas');
  assert.deepEqual(memorySummary(clearMemory()), []);
});

test('deleteMemoryField clears one field, supports aliases, never mutates', () => {
  const before = sanitizeMemory({
    consent: true, personalRanking: true, budget: 10000, brand: 'Nike',
    useCase: 'running', priorities: ['grip'], excludedBrands: ['Puma'],
  });
  const after = deleteMemoryField(before, 'use_case');
  assert.equal(after.useCase, null);
  assert.equal(before.useCase, 'running'); // input untouched
  assert.equal(deleteMemoryField(before, 'brand').brands.length, 0);
  assert.deepEqual(deleteMemoryField(before, 'unknown_field'), before);
  const revoked = deleteMemoryField(before, 'consent');
  assert.equal(revoked.consent, false);
  assert.equal(revoked.personalRanking, false);
});

test('clearMemory returns fresh independent objects', () => {
  const a = clearMemory();
  a.priorities.push('x');
  a.feedback.likedBrands.push('y');
  assert.deepEqual(clearMemory().priorities, []);
  assert.deepEqual(clearMemory().feedback.likedBrands, []);
});

test('createMemoryStore only persists with consent (injectable adapter)', () => {
  const backing = new Map();
  const store = createMemoryStore(backing);
  assert.equal(store.save({ consent: false, budget: 1000 }).saved, false);
  assert.equal(backing.size, 0);
  assert.equal(store.save({ consent: true, budget: 1000, brand: 'Sony' }).saved, true);
  assert.equal(store.load().budget, 1000);
  // Saving a revoked-consent memory wipes what was stored.
  store.save({ consent: false, budget: 1000 });
  assert.equal(backing.size, 0);
  assert.deepEqual(store.load(), clearMemory());
  backing.set('shopsmart.chatbotMemory.v1', '{broken json');
  assert.deepEqual(store.load(), clearMemory());
});

// --- Clarification: exactly one highest-value question ----------------------

test('nextClarification asks category first, then budget', () => {
  const first = nextClarification({});
  assert.equal(first.field, 'category');
  assert.ok(first.options.length > 0);
  assert.ok(first.valueScore > 0 && first.reason);
  const second = nextClarification({ category: 'phones' });
  assert.equal(second.field, 'budget');
  assert.ok(second.options.every((o) => typeof o.value === 'number'));
  assert.ok(second.valueScore < first.valueScore);
});

test('nextClarification asks size only for clothing/footwear', () => {
  const shoes = nextClarification({ category: 'shoes', budget: 5000 });
  assert.equal(shoes.field, 'size');
  assert.ok(shoes.options.some((o) => o.label.startsWith('UK')));
  const phones = nextClarification({ category: 'phones', budget: 5000 });
  assert.equal(phones.field, 'use_case'); // size skipped for phones
});

test('nextClarification never re-asks known or asked_questions fields', () => {
  const state = { category: 'shoes', asked_questions: ['budget', 'size'] };
  assert.equal(nextClarification(state).field, 'use_case');
  const done = nextClarification({
    category: 'shoes', budget: 5000, size: 'UK 9', use_case: 'running', brand: 'Nike',
  });
  assert.equal(done, null);
  const allAsked = nextClarification({
    asked_questions: ['category', 'budget', 'size', 'use_case', 'brand'],
  });
  assert.equal(allAsked, null);
});

test('nextClarification ends at brand and never invents brand options', () => {
  const q = nextClarification({ category: 'phones', budget: 20000, use_case: 'gaming' });
  assert.equal(q.field, 'brand');
  assert.deepEqual(q.options, []);
  const withBrands = nextClarification({
    category: 'phones', budget: 20000, use_case: 'gaming', brandOptions: ['Samsung', 'Apple'],
  });
  assert.deepEqual(withBrands.options.map((o) => o.label), ['Samsung', 'Apple']);
  // "No preference" counts as answered.
  assert.equal(nextClarification({
    category: 'phones', budget: 20000, use_case: 'gaming', brand: 'no preference',
  }), null);
});

test('nextClarification uses consented memory as known, ignores unconsented', () => {
  const base = { category: 'shoes' };
  assert.equal(nextClarification({
    ...base, memory: { consent: true, budget: 5000, size: 'UK 9' },
  }).field, 'use_case');
  assert.equal(nextClarification({
    ...base, memory: { consent: false, budget: 5000, size: 'UK 9' },
  }).field, 'budget');
});

// --- Feedback: why-not reasons + instant re-rank ----------------------------

const catalog = () => [
  { id: 'a', title: 'Nike Runner', brand: 'Nike', price: 8000 },
  { id: 'b', title: 'Adidas Runner', brand: 'Adidas', price: 6000 },
  { id: 'c', title: 'Nike Court', brand: 'Nike', price: 12000 },
  { id: 'd', title: 'Puma Runner', brand: 'Puma', price: 4000 },
];

test('WHY_NOT_REASONS has the eight required ids with labels', () => {
  assert.deepEqual(WHY_NOT_REASONS.map((r) => r.id), [
    'too_expensive', 'wrong_brand', 'missing_feature', 'poor_reviews',
    'wrong_size', 'style', 'already_own', 'other',
  ]);
  assert.ok(WHY_NOT_REASONS.every((r) => r.label.length > 0));
});

test('thumbs up lifts target and same brand, without mutating input', () => {
  const input = catalog();
  const snapshot = JSON.parse(JSON.stringify(input));
  const result = applyFeedback(input, { productId: 'c', vote: 'up' }, clearMemory());
  assert.deepEqual(input, snapshot);
  assert.equal(result.products[0].id, 'c');
  assert.ok(ids(result.products).indexOf('a') < ids(result.products).indexOf('b'));
  assert.deepEqual(result.learned.likedBrands, ['Nike']);
  assert.match(result.products[0].feedback_rank_reason, /liked/);
  assert.equal(result.changed, true);
});

test('too_expensive demotes target and everything pricier', () => {
  const result = applyFeedback(catalog(),
    { productId: 'a', vote: 'down', whyNot: 'too_expensive' }, clearMemory());
  const order = ids(result.products);
  assert.equal(order[order.length - 1], 'a');
  assert.ok(order.indexOf('c') > order.indexOf('b')); // 12000 pushed below 6000
  assert.ok(order.indexOf('c') > order.indexOf('d'));
  assert.equal(result.learned.maxPriceHint, 8000);
  assert.match(result.explanation, /8,000/);
});

test('wrong_brand demotes the whole brand and learns the dislike', () => {
  const result = applyFeedback(catalog(),
    { productId: 'a', vote: 'down', why_not: 'wrong_brand' }, clearMemory());
  const order = ids(result.products);
  assert.ok(order.indexOf('b') < order.indexOf('c'));
  assert.ok(order.indexOf('d') < order.indexOf('c'));
  assert.deepEqual(result.learned.dislikedBrands, ['Nike']);
});

test('style/missing_feature demote only the target, no brand generalization', () => {
  const result = applyFeedback(catalog(),
    { productId: 'a', vote: 'down', whyNot: 'style' }, clearMemory());
  assert.equal(ids(result.products).at(-1), 'a');
  assert.equal(result.products[0].id, 'b'); // rest keep relative order
  assert.deepEqual(result.learned.likedBrands, []);
  assert.deepEqual(result.learned.dislikedBrands, []);
  assert.equal(result.learned.maxPriceHint, null);
});

test('learned feedback persists only with consent, else sessionLearned', () => {
  const feedback = { productId: 'a', vote: 'down', whyNot: 'wrong_brand' };
  const noConsent = applyFeedback(catalog(), feedback, { consent: false });
  assert.deepEqual(noConsent.memory.feedback.dislikedBrands, []);
  assert.deepEqual(noConsent.sessionLearned.dislikedBrands, ['Nike']);
  assert.equal(noConsent.appliedToMemory, false);
  assert.match(noConsent.explanation, /Not saved across sessions/);

  const consented = applyFeedback(catalog(), feedback, { consent: true });
  assert.deepEqual(consented.memory.feedback.dislikedBrands, ['Nike']);
  assert.equal(consented.sessionLearned, null);
  assert.equal(consented.appliedToMemory, true);
});

test('invalid feedback is a no-op copy with an honest explanation', () => {
  const input = catalog();
  const result = applyFeedback(input, { productId: 'missing', vote: 'down' }, clearMemory());
  assert.deepEqual(ids(result.products), ids(input));
  assert.equal(result.changed, false);
  assert.match(result.explanation, /No feedback was applied/);
  assert.notEqual(result.products[0], input[0]); // still copies
});

// --- Personal ranking --------------------------------------------------------

test('personalRank is off without consent or without opt-in', () => {
  const input = catalog();
  for (const memory of [
    { consent: false, personalRanking: true, brand: 'Puma' },
    { consent: true, personalRanking: false, brand: 'Puma' },
    null,
  ]) {
    const result = personalRank(input, memory);
    assert.equal(result.applied, false);
    assert.deepEqual(ids(result.products), ids(input));
    assert.match(result.explanation, /off/);
    assert.ok(result.products.every((p) => p.personal_boost === 0));
  }
});

test('personalRank boosts saved brand/budget/size/use-case with reasons, capped', () => {
  const products = [
    { id: 'x', title: 'Generic running shoe', brand: 'Puma', price: 9000, sizes: ['UK 8'] },
    { id: 'y', title: 'Nike running shoe with grip', brand: 'Nike', price: 7000, sizes: ['UK 9'] },
  ];
  const result = personalRank(products, {
    consent: true, personalRanking: true, brand: 'Nike', budget: 8000,
    size: 'UK 9', useCase: 'running', priorities: ['grip'],
    feedback: { likedBrands: ['Nike'] },
  });
  assert.equal(result.applied, true);
  assert.equal(result.products[0].id, 'y');
  assert.ok(result.products[0].personal_boost <= PERSONAL_BOOST_CAP);
  assert.ok(result.products[0].personal_rank_reasons.length >= 4);
  assert.ok(result.products[1].personal_boost < 0); // over budget
  assert.equal(products[0].personal_boost, undefined); // input not mutated
});

test('personalRank penalizes excluded brands below everything else', () => {
  const result = personalRank(catalog(), {
    consent: true, personalRanking: true, excludedBrands: ['Nike'],
  });
  const order = ids(result.products);
  assert.ok(order.indexOf('b') < order.indexOf('a'));
  assert.ok(order.indexOf('d') < order.indexOf('c'));
  const nike = result.products.find((p) => p.id === 'a');
  assert.match(nike.personal_rank_reasons.join(' '), /exclude/);
});

// --- Retailer status honesty --------------------------------------------------

test('retailerStatusRows normalizes arrays and maps, never claims live', () => {
  const rows = retailerStatusRows([
    { retailer: 'Amazon', status: 'blocked' },
    { retailer: 'Flipkart', status: 'live' },
    { retailer: 'Croma', status: 'rate-limited' },
    { retailer: 'amazon', status: 'ok' }, // duplicate dropped
  ]);
  assert.equal(rows.length, 3);
  assert.equal(rows[0].blocked, true);
  assert.match(rows[0].statusLabel, /Blocked/);
  assert.ok(rows.every((r) => r.live === false && r.canClaimLive === false));
  assert.ok(rows.every((r) => !/^live/i.test(r.statusLabel)));
  assert.match(rows[1].statusLabel, /not verified live/);
  assert.equal(rows[2].status, 'rate_limited');

  const fromMap = retailerStatusRows({ retailer_status: { Amazon: 'captcha', Myntra: { status: 'dataset' } } });
  assert.equal(fromMap[0].status, 'captcha');
  assert.match(fromMap[1].statusLabel, /Recorded data only/);
  assert.deepEqual(retailerStatusRows(null), []);
  assert.equal(retailerStatusRows([{ retailer: 'X', status: 'weird' }])[0].status, 'unknown');
});

// --- Review evidence -----------------------------------------------------------

test('reviewEvidenceLabel: insufficient below 5 analyzed or 2 sources', () => {
  assert.equal(reviewEvidenceLabel({ analyzed: 4, sourceCount: 5 }).level, 'insufficient');
  assert.equal(reviewEvidenceLabel({ analyzed: 100, sourceCount: 1 }).level, 'insufficient');
  assert.equal(reviewEvidenceLabel({}).level, 'insufficient');
  const bundlesOnly = reviewEvidenceLabel({ analyzed: 0, sourceCount: 0, bundles: 50 });
  assert.equal(bundlesOnly.level, 'insufficient'); // bundles alone never suffice
  assert.equal(bundlesOnly.sufficient, false);
});

test('reviewEvidenceLabel: limited then available as evidence grows', () => {
  assert.equal(reviewEvidenceLabel({ analyzed: 5, sourceCount: 2 }).level, 'limited');
  assert.equal(reviewEvidenceLabel({ analyzed: 19, sourceCount: 4 }).level, 'limited');
  const strong = reviewEvidenceLabel({ analyzed: 40, sourceCount: 3, bundles: 2 });
  assert.equal(strong.level, 'available');
  assert.equal(strong.sufficient, true);
  assert.match(strong.label, /available/);
});

// --- Voice confidence -----------------------------------------------------------

test('voiceConfidence bands confidence and always requires confirmation', () => {
  assert.equal(voiceConfidence({ transcript: 'shoes under 5000', confidence: 0.95 }).band, 'high');
  assert.equal(voiceConfidence({ transcript: 'shoes', confidence: 0.7 }).band, 'medium');
  assert.equal(voiceConfidence({ transcript: 'shoes', confidence: 0.4 }).band, 'low');
  assert.equal(voiceConfidence({ transcript: 'shoes' }).band, 'unknown');
  assert.equal(voiceConfidence({ transcript: 'shoes', confidence: 92 }).band, 'high'); // percent form
  for (const confidence of [0.99, 0.5, undefined]) {
    const result = voiceConfidence({ transcript: 'shoes', confidence });
    assert.equal(result.confirmationRequired, true);
    assert.equal(result.canSendWithoutReview, false);
  }
});

test('voiceConfidence detects Hindi, Telugu and Hinglish', () => {
  assert.equal(voiceConfidence({ transcript: 'मुझे जूते चाहिए', confidence: 0.9 }).suggestedLanguage, 'hi');
  assert.equal(voiceConfidence({ transcript: 'నాకు బూట్లు కావాలి', confidence: 0.9 }).suggestedLanguage, 'te');
  const hinglish = voiceConfidence({ transcript: 'mujhe sasta wala phone chahiye', confidence: 0.8 });
  assert.equal(hinglish.suggestedLanguage, 'hinglish');
  assert.equal(hinglish.script, 'latin');
  assert.equal(voiceConfidence({ transcript: 'naaku manchi phone kavali', confidence: 0.8 }).suggestedLanguage, 'te');
  assert.equal(voiceConfidence({ transcript: 'running shoes please', confidence: 0.9 }).suggestedLanguage, 'en');
});

test('voiceConfidence warns about numbers and brands at low confidence', () => {
  const result = voiceConfidence({
    transcript: 'Nike shoes under 5000 rupees', confidence: 0.5,
    alternatives: ['Nike shoes under 15000 rupees'],
  });
  assert.ok(result.warnings.some((w) => /numbers/i.test(w)));
  assert.ok(result.warnings.some((w) => /brand/i.test(w)));
  assert.ok(result.warnings.some((w) => /[Oo]ther transcriptions/.test(w)));
  assert.ok(voiceConfidence({ transcript: '', confidence: 0.9 }).warnings.length > 0);
});

// --- Image confidence -------------------------------------------------------------

test('imageConfidence bands scores and never claims an exact match', () => {
  assert.equal(imageConfidence(0.95, 'clip').band, 'high');
  assert.equal(imageConfidence(0.7).band, 'medium');
  assert.equal(imageConfidence(0.5).band, 'low');
  assert.equal(imageConfidence(0.2).band, 'very_low');
  assert.equal(imageConfidence(null).band, 'unknown');
  assert.equal(imageConfidence({ score: 88, model: 'vit' }).band, 'high'); // percent form
  for (const score of [1, 0.99, 0.5, null]) {
    assert.equal(imageConfidence(score).exactMatchClaimed, false);
  }
  assert.match(imageConfidence(0.99).label, /not a guaranteed exact match/);
});

test('imageConfidence downgrades when the margin over rivals is narrow', () => {
  assert.equal(imageConfidence(0.9, 'clip', 0.02).band, 'low'); // two steps down
  assert.equal(imageConfidence(0.9, 'clip', 0.06).band, 'medium');
  assert.equal(imageConfidence(0.9, 'clip', 0.4).band, 'high');
  assert.ok(imageConfidence(0.9, 'clip', 0.02).warnings.length > 0);
});

// --- Watches -----------------------------------------------------------------------

test('sanitizeWatches validates, dedupes and caps', () => {
  const watches = sanitizeWatches([
    { productId: 'a', kind: 'price-drop', targetPrice: 5000 },
    { productId: 'a', kind: 'price_drop', targetPrice: 4000 },
    { kind: 'price_drop' },
    'junk',
    { product_id: 'b', type: 'back-in-stock' },
  ]);
  assert.equal(watches.length, 2);
  assert.equal(watches[0].id, 'watch:a:price_drop');
  assert.equal(watches[1].kind, 'back_in_stock');
  assert.deepEqual(sanitizeWatches(null), []);
});

test('addWatch requires consent and updates duplicates', () => {
  const product = { id: 'a', title: 'Nike Runner', brand: 'Nike', price: 8000 };
  const denied = addWatch([], product, { consent: false, targetPrice: 6000 });
  assert.equal(denied.added, false);
  assert.equal(denied.status, 'blocked_no_consent');
  assert.deepEqual(denied.watches, []);

  const added = addWatch([], product, { consent: true, targetPrice: 6000 });
  assert.equal(added.added, true);
  assert.equal(added.watch.targetPrice, 6000);
  const updated = addWatch(added.watches, product, { consent: true, targetPrice: 5500 });
  assert.equal(updated.updated, true);
  assert.equal(updated.watches.length, 1);
  assert.equal(updated.watches[0].targetPrice, 5500);
});

test('removeWatch removes by watch id or product id', () => {
  const { watches } = addWatch([], { id: 'a', title: 'X', price: 100 }, { consent: true });
  assert.equal(removeWatch(watches, 'watch:a:price_drop').removed, true);
  assert.equal(removeWatch(watches, 'a').removed, true);
  assert.equal(removeWatch(watches, 'nope').removed, false);
  assert.equal(watches.length, 1); // input untouched
});

test('evaluateWatches fires only on authorized live offers with consent', () => {
  const { watches } = addWatch([], { id: 'a', title: 'Nike Runner', price: 8000 },
    { consent: true, targetPrice: 6000 });

  // Recorded / unauthorized / non-live offers never alert.
  for (const offer of [
    { productId: 'a', price: 5000 },
    { productId: 'a', price: 5000, authorized: true, live: false },
    { productId: 'a', price: 5000, authorized: false, live: true },
  ]) {
    const result = evaluateWatches(watches, [offer], { consent: true });
    assert.deepEqual(result.alerts, []);
    assert.equal(result.status, 'blocked_no_authorized_feed');
    assert.equal(result.results[0].status, 'blocked_no_authorized_feed');
  }

  // Authorized + live but above target: watching, no alert.
  const watching = evaluateWatches(watches,
    [{ productId: 'a', price: 7000, authorized: true, live: true }], { consent: true });
  assert.equal(watching.status, 'watching');
  assert.deepEqual(watching.alerts, []);

  // Authorized + live at/below target: exactly one honest alert.
  const fired = evaluateWatches(watches,
    [{ productId: 'a', price: 5900, authorized: true, live: true, retailer: 'Example Store' }],
    { consent: true });
  assert.equal(fired.status, 'alerts_triggered');
  assert.equal(fired.alerts.length, 1);
  assert.equal(fired.alerts[0].type, 'price_drop');
  assert.match(fired.alerts[0].message, /authorized live offer/);

  // Even a perfect offer cannot alert without consent.
  const noConsent = evaluateWatches(watches,
    [{ productId: 'a', price: 100, authorized: true, live: true }], { consent: false });
  assert.deepEqual(noConsent.alerts, []);
  assert.equal(noConsent.status, 'blocked_no_consent');
});

test('evaluateWatches handles back-in-stock and missing offers', () => {
  const { watches } = addWatch([], { id: 'b', title: 'Rare Shoe', price: 3000, in_stock: false },
    { consent: true, kind: 'back_in_stock' });
  const fired = evaluateWatches(watches,
    [{ productId: 'b', price: 3000, inStock: true, authorized: true, live: true }],
    { consent: true });
  assert.equal(fired.alerts[0].type, 'back_in_stock');

  const noOffer = evaluateWatches(watches, [], { consent: true });
  assert.deepEqual(noOffer.alerts, []);
  assert.equal(noOffer.results[0].status, 'blocked_no_authorized_feed');
  assert.equal(evaluateWatches([], [], { consent: true }).status, 'no_watches');
});

// --- Stream status + cache -----------------------------------------------------------

test('streamStatusLabel maps events and stays honest about cache', () => {
  assert.match(streamStatusLabel('searching'), /Searching/);
  assert.match(streamStatusLabel({ type: 'streaming' }), /Writing/);
  assert.match(streamStatusLabel('cache_hit'), /cached results/);
  assert.equal(streamStatusLabel('done'), 'Done');
  assert.equal(streamStatusLabel('something-new'), 'Working…');
  assert.ok(!/live/i.test(streamStatusLabel('fetching')));
});

test('instantStatusSteps marks done/current/pending', () => {
  const initial = instantStatusSteps();
  assert.equal(initial[0].status, 'current');
  assert.ok(initial.slice(1).every((s) => s.status === 'pending'));
  const mid = instantStatusSteps('comparing');
  assert.deepEqual(mid.map((s) => s.status), ['done', 'done', 'current', 'pending']);
});

test('isCacheFresh respects ttl, expiry and clock skew', () => {
  const now = 1_700_000_000_000;
  assert.equal(isCacheFresh({ cachedAt: now - 1000 }, now, 60_000), true);
  assert.equal(isCacheFresh({ cachedAt: now - 61_000 }, now, 60_000), false);
  assert.equal(isCacheFresh({ cachedAt: now - 1000, ttlMs: 500 }, now), false);
  assert.equal(isCacheFresh({ expiresAt: now + 1000 }, now), true);
  assert.equal(isCacheFresh({ expiresAt: now - 1 }, now), false);
  assert.equal(isCacheFresh(now - 1000, now, 60_000), true); // bare timestamp
  assert.equal(isCacheFresh({ cachedAt: now + 60_000 }, now, 60_000), false); // future
  assert.equal(isCacheFresh(null, now), false);
  assert.equal(isCacheFresh({}, now), false);
});
