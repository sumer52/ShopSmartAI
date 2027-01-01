"""Evaluate review cue flags against a caller-supplied labeled test split.

For CG/OR datasets, this measures flag overlap with generated-vs-original text;
these labels are NOT deceptive purchase manipulation ground truth. Do not import
benchmark texts into product evidence or use this to claim fake-review accuracy.
"""
import argparse,hashlib,json
from collections import Counter
from pathlib import Path
from backend.review_intelligence import analyze,VERSION

def evaluate(rows):
    counts=Counter()
    for row in rows:
        label=row['label']
        if label not in ('CG','OR'):raise ValueError('Expected CG or OR dataset labels')
        out=analyze([('sample',str(row['text_']),'benchmark')],metadata={'sample':{'rating':float(row['rating'])}})
        flagged=out['credibility_counts'].get('potentially suspicious',0)>0
        counts[label,flagged]+=1
    tp,fp,fn,tn=counts['CG',True],counts['OR',True],counts['CG',False],counts['OR',False]
    n=tp+fp+fn+tn
    div=lambda x,y:round(x/y,6) if y else None
    return {'method':VERSION,'rows':n,'label_scope':'computer-generated vs original text; not demonstrated review fraud','confusion_matrix':{'CG_flagged':tp,'CG_not_flagged':fn,'OR_flagged':fp,'OR_not_flagged':tn},'metrics':{'flag_precision_for_CG':div(tp,tp+fp),'flag_recall_for_CG':div(tp,tp+fn),'OR_flag_rate':div(fp,fp+tn),'binary_overlap_accuracy':div(tp+tn,n)},'limitations':'Each row analyzed independently: product group, reviewer identity, purchase and date metadata are unavailable. No inferred duplicate/burst evidence across unrelated products. This is a stress test, not a real-world manipulation detector validation.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('parquet',type=Path);a=p.parse_args()
    import pandas as pd
    d=pd.read_parquet(a.parquet)
    result=evaluate(d.to_dict('records'));result['input_sha256']=hashlib.sha256(a.parquet.read_bytes()).hexdigest()
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
