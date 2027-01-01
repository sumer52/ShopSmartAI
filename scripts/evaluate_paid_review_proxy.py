"""Offline product-grouped evaluation of the existing review cue engine.

Research release: https://github.com/bretthollenbeck/fake-reviews-data
(2026-03 update). Labels here are deliberately conservative proxy labels
constructed from the researchers' rule-labeled reviewers, classified products,
ratings and known recruitment start dates. They are not proven fraud judgments.
No raw dataset text, product IDs, reviewer IDs or reviews are exported.
"""
import argparse,collections,csv,hashlib,io,json,zipfile
from pathlib import Path
from backend.review_intelligence import analyze,VERSION

def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def labelled(r,same_star=False):
 if r['reviewer_labeled_fake']=='1.0' and r['fake_review_product']=='True' and r['review_rating']=='5' and r['fake_review_campaign_start_date'] and r['review_date']>=r['fake_review_campaign_start_date']:return 'higher_risk_proxy'
 if r['reviewer_labeled_honest']=='1.0' and r['review_rating'] in (('5',) if same_star else ('1','2','3','4')):return 'lower_risk_proxy'
 return None

def read(path,consume):
 with zipfile.ZipFile(path) as z:
  with z.open('public_reviews_dataset_cleaned.csv') as f:
   for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):consume(r)

def metric(c):
 tp,fp,fn,tn=[c[k] for k in ('tp','fp','fn','tn')]
 div=lambda a,b:round(a/b,6) if b else None
 return {'confusion_matrix':{k:c[k] for k in ('tp','fp','fn','tn')},'precision':div(tp,tp+fp),'recall':div(tp,tp+fn),'false_positive_rate':div(fp,fp+tn),'balanced_accuracy':round((tp/(tp+fn)+tn/(tn+fp))/2,6) if tp+fn and tn+fp else None}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('--products',type=int,default=400);p.add_argument('--same-star-control',action='store_true');a=p.parse_args()
 if not 1<=a.products<=1000:p.error('Choose 1–1000 product groups')
 groups=set();total=0
 def first(r):
  nonlocal total
  total+=1
  if r['asin']:groups.add(r['asin'])
 read(a.archive,first)
 selected=set(sorted(groups,key=lambda x:digest('shopsmart-paid-cue-eval-v1:'+x))[:a.products])
 data=collections.defaultdict(dict)
 def collect(r):
  if r['asin'] not in selected or not r['review_id'] or not r['review_text'].strip():return
  data[r['asin']].setdefault(r['review_id'],(r['review_text'][:4000],float(r['review_rating']),r['review_date'],labelled(r,a.same_star_control)))
 read(a.archive,collect)
 checks=collections.defaultdict(collections.Counter);labels=collections.Counter();analyzed=0;used=0
 for asin,entries in data.items():
  chosen=sorted(entries,key=lambda x:digest('shopsmart-review-sample:'+x))[:500]
  rows=[(rid,entries[rid][0],'research-benchmark') for rid in chosen]
  metadata={rid:{'rating':entries[rid][1],'reviewed_at':entries[rid][2] or None} for rid in chosen}
  result=analyze(rows,metadata);analyzed+=len(chosen);used+=1
  for audit in result['audit']:
   label=entries[audit['review_id']][3]
   if label is None:continue
   labels[label]+=1
   actual=label=='higher_risk_proxy'
   predictions={'any_suspicious_cue':audit['classification']=='potentially suspicious','ranking_discount_cue':bool(set(audit['reasons']).intersection({'duplicate text','near-identical text','incentive disclosure'}))}
   for name,pred in predictions.items():checks[name]['tp' if actual and pred else 'fn' if actual else 'fp' if pred else 'tn']+=1
 out={'method':VERSION,'source':'https://github.com/bretthollenbeck/fake-reviews-data','data_release':'March 2026','citation':'He et al., 2022, PNAS, doi:10.1073/pnas.2211932119; Feldman, Tosyali, Overgoor, 2025, doi:10.2139/ssrn.5156231; research use only; no redistributed raw reviews','input_sha256':hashlib.sha256(a.archive.read_bytes()).hexdigest(),'source_rows':total,'source_products':len(groups),'sample_product_groups':used,'sample_reviews_analyzed':analyzed,'labelled_review_count':sum(labels.values()),'proxy_label_counts':dict(labels),'metrics':{k:metric(v) for k,v in checks.items()},'proxy_rules':{'higher_risk':'5 stars, classified fake-review-purchasing product, rule-labeled fake reviewer, on or after known recruitment start date','lower_risk':'rule-labeled honest reviewer with 5 stars (rating-matched control)' if a.same_star_control else 'rule-labeled honest reviewer with 1–4 stars'},'limitations':'Non-random-source research corpus from Amazon, historical scraped reviews, inferred proxy labels not verified fraud; deterministic hash sample of products, at most 500 reviews per product, ambiguous rows included only as comparison context, not labeled evaluation; no product-linked production data. Detection can miss paid reviews with ordinary wording. No claimed real-world accuracy.'}
 print(json.dumps(out,indent=2))
if __name__=='__main__':main()
