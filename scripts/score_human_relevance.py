"""Compute Precision@5 and NDCG@5 only after independent human labels exist.
The packet lists candidates in product-ID order; ranking is read separately.
Recall is intentionally not calculated without exhaustive relevance judgments.
"""
import argparse,json,math
from pathlib import Path
def score(packet,rankings):
 if not packet or len(packet)!=len(rankings):raise ValueError('Review packet and rankings must have matching queries')
 p5=[];ndcg=[];top=[];skipped=0
 for entry,ranked in zip(packet,rankings):
  if entry['query']!=ranked['query']:raise ValueError('Query mismatch')
  grades={}
  for p in entry['items']:
   grade=p.get('grade')
   if type(grade) is not int or grade not in (0,1,2,3):raise ValueError('Complete human ordinal grades (0-3) required; no missing or AI-inferred labels')
   if p['id'] in grades:raise ValueError('Duplicate label')
   grades[p['id']]=grade
  ids=[p['id'] for p in ranked['products'][:5]]
  if len(set(ids))!=len(ids) or set(ids)!=set(grades):raise ValueError('Candidate IDs must exactly match the ranked output')
  if not ids:skipped+=1;continue
  values=[grades[x] for x in ids]
  # Precision@5 uses a fixed denominator of five; absent positions are irrelevant.
  p5.append(sum(g>=2 for g in values)/5)
  top.append(values[0]>=2)
  dcg=lambda v:sum((2**g-1)/math.log2(i+2) for i,g in enumerate(v))
  ideal=dcg(sorted(values,reverse=True))
  if ideal:ndcg.append(dcg(values)/ideal)
 if not p5:raise ValueError('No judged nonempty ranking')
 return {'judged_nonempty_queries':len(p5),'empty_queries_reported_separately':skipped,'precision_at_5':sum(p5)/len(p5),'top_relevant_rate':sum(top)/len(top),'ndcg_at_5_on_judged_candidates':sum(ndcg)/len(ndcg) if ndcg else None,'ndcg_scope':'ideal order within judged returned candidates only; not exhaustive catalog relevance','recall_at_5':None}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('packet');p.add_argument('rankings');p.add_argument('--human-reviewer',required=True,help='Reviewer identifier confirming independent human judgment; do not use AI-generated grades')
 args=p.parse_args()
 if not args.human_reviewer.strip():raise SystemExit('Human reviewer identifier is required')
 result=score(json.loads(Path(args.packet).read_text()),json.loads(Path(args.rankings).read_text()))
 print(json.dumps(result,indent=2))
