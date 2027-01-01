"""Research-only same-star, product/reviewer-disjoint text classifier evaluation.
No raw review text, reviewer IDs, fitted model, or predictions exported.
Labels are proxies, not fraud judgments; never used to enable production ranking.
"""
import argparse,collections,csv,hashlib,io,json,re,zipfile
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,roc_auc_score,confusion_matrix,precision_score,recall_score,balanced_accuracy_score
from scripts.evaluate_paid_review_proxy import labelled

def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);a=p.parse_args()
 rows=[];seen=set();total=0
 with zipfile.ZipFile(a.archive) as z:
  with z.open('public_reviews_dataset_cleaned.csv') as f:
   for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):
    total+=1;label=labelled(r,True)
    if not label or not r['asin'] or not r['reviewer_id'] or not r['review_id'] or r['review_id'] in seen:continue
    text=' '.join(re.findall(r'\w+',r['review_text'][:4000].casefold()))
    if len(text.split())<4:continue
    seen.add(r['review_id']);rows.append((r['asin'],r['reviewer_id'],text,int(label=='higher_risk_proxy')))
 # Deterministic three-way product split. Cross-set reviewers and normalized exact
 # duplicate reviews are removed from train/calibration, not from the final test.
 partitions=[[],[],[]]
 for row in rows:
  n=int(digest('V48-review-product-split-v1:'+row[0])[:8],16)%10
  partitions[0 if n<6 else 1 if n<8 else 2].append(row)
 train,cal,test=partitions
 test_reviewers={x[1] for x in test};test_texts={x[2] for x in test}
 cal=[x for x in cal if x[1] not in test_reviewers and x[2] not in test_texts]
 blocked_reviewers=test_reviewers|{x[1] for x in cal};blocked_texts=test_texts|{x[2] for x in cal}
 train=[x for x in train if x[1] not in blocked_reviewers and x[2] not in blocked_texts]
 assert set(x[0] for x in train).isdisjoint(x[0] for x in test)
 assert set(x[1] for x in train).isdisjoint(x[1] for x in test)
 assert set(x[2] for x in train).isdisjoint(x[2] for x in test)
 assert all(len(set(x[3] for x in v))==2 for v in (train,cal,test))
 # Only review text. No label-derived behavior, product ID, rating, campaign date,
 # reviewer ID, reviewer history, Amazon takedown flag or proxy-label fields enter features.
 tfidf=TfidfVectorizer(ngram_range=(1,2),min_df=3,max_features=50000,sublinear_tf=True,strip_accents='unicode',dtype=__import__('numpy').float64)
 model=LogisticRegression(max_iter=500,class_weight='balanced',random_state=48)
 model.fit(tfidf.fit_transform([x[2] for x in train]),[x[3] for x in train])
 ycal=[x[3] for x in cal];pcal=model.predict_proba(tfidf.transform([x[2] for x in cal]))[:,1]
 # Lock threshold on calibration only: maximize recall under <=5% false-positive rate.
 candidates=[]
 for t in [i/100 for i in range(50,101)]:
  tn,fp,fn,tp=confusion_matrix(ycal,pcal>=t,labels=[0,1]).ravel();fpr=fp/(fp+tn)
  if fpr<=.05:candidates.append((tp/(tp+fn),-fpr,t))
 threshold=max(candidates)[2] if candidates else 1.
 y=[x[3] for x in test];scores=model.predict_proba(tfidf.transform([x[2] for x in test]))[:,1]
 def metrics(t):
  pred=scores>=t;tn,fp,fn,tp=map(int,confusion_matrix(y,pred,labels=[0,1]).ravel())
  return {'threshold':t,'tp':tp,'fp':fp,'fn':fn,'tn':tn,'precision':float(precision_score(y,pred,zero_division=0)),'recall':float(recall_score(y,pred)),'false_positive_rate':fp/(fp+tn),'balanced_accuracy':float(balanced_accuracy_score(y,pred))}
 def counts(rows):
  return {'reviews':len(rows),'products':len({x[0] for x in rows}),'reviewers':len({x[1] for x in rows}),'higher_risk_proxy':sum(x[3] for x in rows),'lower_risk_proxy':sum(1-x[3] for x in rows)}
 out={'source':'https://github.com/bretthollenbeck/fake-reviews-data','archive_sha256':hashlib.sha256(a.archive.read_bytes()).hexdigest(),'source_rows':total,'method':'TF-IDF word unigrams/bigrams + balanced logistic regression; research only; rating-matched 5-star proxies','split':{'train':counts(train),'calibration':counts(cal),'test':counts(test),'product_reviewer_and_exact_text_disjoint':True},'heldout_roc_auc':float(roc_auc_score(y,scores)),'heldout_average_precision':float(average_precision_score(y,scores)),'heldout_default':metrics(.5),'heldout_calibrated':metrics(threshold),'production_model_enabled':False,'limitations':['Amazon US historical research proxy labels; not adjudicated fraud or Flipkart India ground truth','Proxy labels defined partly via reviewer behavior; dataset selection and text distribution bias remain','No reviewer identity, label-related metadata or rating enters features','No model or raw text exported; no customer-facing classification enabled.'] }
 print(json.dumps(out,indent=2))
if __name__=='__main__':main()
