"""Offline retailer-specific evaluation of the deployed review cues and rank adjustment.

Requires an independently annotated, authorized feed. Never imports reviews,
calls a retailer, trains on the held-out labels, or prints content, reviewer IDs,
review IDs or URLs. The operator must verify the license and annotation provenance.
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from backend import review_intelligence, review_rank


class LabeledReview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    review: review_rank.AuthorizedReview
    label: Literal['confirmed_manipulation', 'audited_nonmanipulation', 'uncertain']
    evidence_ref: str = Field(min_length=8, max_length=300)


class Manifest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    retailer: Literal['Flipkart', 'Amazon India']
    dataset_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    authorization_reference: str = Field(min_length=8, max_length=300)
    labeling_protocol_reference: str = Field(min_length=8, max_length=300)
    held_out_independently_reviewed: Literal[True]


def metrics(rows):
    tp, fp = rows['tp'], rows['fp']
    fn, tn = rows['fn'], rows['tn']
    divide = lambda x, y: round(x / y, 6) if y else None
    return {'confusion_matrix': {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn},
            'precision': divide(tp, tp+fp), 'recall': divide(tp, tp+fn),
            'false_positive_rate': divide(fp, fp+tn),
            'specificity': divide(tn, fp+tn),
            'f1': divide(2*tp, 2*tp+fp+fn)}


def evaluate(records, *, retailer, authorization_confirmed=False):
    if authorization_confirmed is not True:
        raise PermissionError('Explicit permission to evaluate the labeled review texts is required')
    if retailer not in ('Flipkart', 'Amazon India'):
        raise ValueError('Unsupported retailer')
    groups = defaultdict(list)
    seen, variants = set(), {}
    for record in records:
        x = LabeledReview.model_validate(record)
        r = x.review
        if r.retailer != retailer:
            raise ValueError('Evaluate a single retailer per run')
        key = (r.external_id, r.external_review_id)
        if key in seen:
            raise ValueError('Duplicate retailer review ID in held-out evaluation')
        if variants.setdefault(r.external_id, r.canonical_product_id) != r.canonical_product_id:
            raise ValueError('Retailer variant maps to multiple canonical products')
        seen.add(key)
        groups[r.canonical_product_id].append(x)
    if not groups:
        raise ValueError('No review records')
    broad, rank, labels = Counter(), Counter(), Counter()
    studied, excluded, product_ranked, product_discounted = 0, 0, 0, 0
    ratings, dates, verified = 0, 0, 0
    for _, group in sorted(groups.items()):
        # Match the runtime ordering and per-product cap. Uncertain labels
        # can contribute textual/date context but cannot become negatives.
        group.sort(key=lambda x: (x.review.external_id, x.review.external_review_id))
        excluded += max(0, len(group)-review_rank.MAX_ANALYZED)
        group = group[:review_rank.MAX_ANALYZED]
        rows, metadata, truth = [], {}, {}
        for i, x in enumerate(group):
            key = str(i)
            r = x.review
            rows.append((key, r.review_text, r.source_url))
            metadata[key] = {'rating': r.rating, 'reviewed_at': r.reviewed_at,
                             'verified_purchase': r.verified_purchase}
            labels[x.label] += 1
            truth[key] = x.label
            ratings += r.rating is not None
            dates += r.reviewed_at is not None
            verified += r.verified_purchase is not None
        result = review_intelligence.analyze(rows, metadata)
        studied += len(rows)
        enough = len(rows) >= review_rank.MIN_SAMPLE
        product_ranked += enough
        eligibles = 0
        for item in result['audit']:
            label = truth[item['review_id']]
            eligible = bool({'duplicate text','near-identical text','incentive disclosure'}.intersection(item['reasons']))
            eligibles += eligible
            if label == 'uncertain':
                continue
            positive = label == 'confirmed_manipulation'
            flagged = item['classification'] == 'potentially suspicious'
            broad['tp' if flagged and positive else 'fp' if flagged else 'fn' if positive else 'tn'] += 1
            rankflag = enough and eligible
            rank['tp' if rankflag and positive else 'fp' if rankflag else 'fn' if positive else 'tn'] += 1
        if enough and review_rank.rating_multiplier({'analyzed': len(rows), 'suspicious': eligibles}) < 1:
            product_discounted += 1
    return {'retailer': retailer, 'method': review_intelligence.VERSION,
            'input_reviews': len(seen), 'analyzed_reviews': studied, 'excluded_by_runtime_cap': excluded,
            'product_groups': len(groups), 'labels': dict(labels),
            'metadata_coverage': {'ratings': ratings, 'dates': dates, 'verified_purchase': verified},
            'cue_metrics': metrics(broad), 'rank_eligible_metrics': metrics(rank),
            'products_meeting_rank_minimum': product_ranked, 'products_discounted': product_discounted,
            'has_both_audited_label_classes': bool(labels['confirmed_manipulation'] and labels['audited_nonmanipulation']),
            'limitations': 'Metrics describe only this independently labeled held-out sample; audited nonmanipulation is not proof of authenticity. Uncertain labels are excluded from the confusion matrices. Labels and variant mappings require verified provenance. No live feed was imported, no fraud verdict is made, and no ranking threshold is optimized here.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('jsonl', type=Path)
    p.add_argument('--manifest', required=True, type=Path)
    p.add_argument('--confirm-evaluation-authorization', required=True, action='store_true')
    a = p.parse_args()
    source = Manifest.model_validate_json(a.manifest.read_text(encoding='utf-8'))
    data = a.jsonl.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != source.dataset_sha256:
        raise ValueError('Dataset does not match manifest checksum')
    try:
        result = evaluate((json.loads(line) for line in data.splitlines() if line.strip()),
                          retailer=source.retailer, authorization_confirmed=a.confirm_evaluation_authorization)
    except Exception:
        # Pydantic validation errors can contain raw review text. Do not print them.
        raise SystemExit('Evaluation rejected: check schema, authorization, retailer and duplicate/variant IDs') from None
    result['input_sha256'] = digest
    result['manifest_sha256'] = hashlib.sha256(a.manifest.read_bytes()).hexdigest()
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
