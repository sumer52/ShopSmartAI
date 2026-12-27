"""Read-only catalog quality gate. Run against a local licensed JSONL snapshot."""
import argparse,json
from pathlib import Path
import pandas as pd

def audit(path):
    frame=pd.read_json(path,lines=True,dtype={'id':str})
    required={'id','name','category','brand','price','currency','specs','source','license','snapshot'}
    missing=required-set(frame.columns)
    if missing:raise ValueError('Missing columns: '+', '.join(sorted(missing)))
    invalid=(~frame['id'].str.fullmatch(r'[a-f0-9]{24}',na=False) | frame['name'].fillna('').str.strip().eq('') | frame['category'].fillna('').str.strip().eq('') | ~pd.to_numeric(frame['price'],errors='coerce').between(0,10000000,inclusive='neither') | ~frame['currency'].str.fullmatch(r'[A-Z]{3}',na=False) | ~frame['source'].str.startswith('https://www.kaggle.com/datasets/',na=False) | frame['license'].fillna('').str.strip().eq('') | frame['snapshot'].fillna('').str.strip().eq('') | ~frame['specs'].map(lambda x:isinstance(x,dict)))
    return {'records':len(frame),'unique_ids':int(frame.id.nunique()),'duplicates':int(frame.id.duplicated().sum()),'invalid_records':int(invalid.sum()),'categories':int(frame.category.nunique()),'sources':frame.source.value_counts().to_dict(),'currencies':frame.currency.value_counts().to_dict()}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('path',type=Path);args=parser.parse_args()
    report=audit(args.path);print(json.dumps(report,indent=2))
    raise SystemExit(int(report['duplicates']>0 or report['invalid_records']>0 or report['records']==0))
