import test from 'node:test';
import assert from 'node:assert/strict';
import {specLabel,specValue,readableSpecs,plainText,readabilityIssues,
  priceKindLabel} from '../shopping-ui.js';

test('readable specs: plain labels, units, no raw keys or ids',()=>{
  assert.deepEqual(
    readableSpecs({ram_gb:'8',battery_mah:'5000',screen_inches:'6.5',
      product_id:'a'.repeat(24),dataset:'kaggle',sku:'XYZ'}),
    ['RAM: 8 GB','Battery: 5,000 mAh','Screen size: 6.5 inch']);
  assert.equal(specLabel('refresh_rate_hz'),'Refresh rate');
  assert.ok(!specLabel('some_new_key').includes('_'));
  assert.equal(specValue('ram_gb','unknown'),'');
});

test('plainText removes jargon and raw ids',()=>{
  const clean=plainText(
    'Recorded catalog specification. Historical dataset price; shortlist '
    +'a'.repeat(24)+' implausible.');
  assert.deepEqual(readabilityIssues(clean),[],clean);
});

test('price label is plain but honest',()=>{
  assert.match(priceKindLabel({}),/Old saved \(historical\) price/);
  assert.match(priceKindLabel({price_kind:'live'}),/Live price/);
});

test('readability gate flags long sentences and jargon',()=>{
  assert.ok(readabilityIssues(Array(30).fill('word').join(' ')+'.')
    .some(i=>i.includes('long sentence')));
  for(const term of ['historical dataset','shortlist','implausible',
                     'insufficient evidence','score_breakdown'])
    assert.ok(readabilityIssues(`This is ${term}.`).length,term);
  assert.deepEqual(readabilityIssues(
    'What I found:\n• I found 5 products.\n\nPrice note: These are old '
    +'saved (historical) prices. Check today\'s price before you buy.'),[]);
});
