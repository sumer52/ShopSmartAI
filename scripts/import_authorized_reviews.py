"""Import contract-authorized review JSONL, not scraped or evaluation data."""
import argparse,json
from pathlib import Path
from backend import review_rank

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('jsonl',type=Path)
    p.add_argument('--confirm-review-authorization',action='store_true',required=True)
    p.add_argument('--init-storage',action='store_true')
    a=p.parse_args()
    if a.init_storage:review_rank.init_storage()
    batch=[]
    with a.jsonl.open(encoding='utf-8') as f:
        for line in f:
            if len(line)>100000:raise ValueError('Oversized line')
            if not line.strip():continue
            batch.append(json.loads(line))
            if len(batch)==500:print(json.dumps(review_rank.ingest(batch,authorization_confirmed=True)));batch=[]
    if batch:print(json.dumps(review_rank.ingest(batch,authorization_confirmed=True)))

if __name__=='__main__':main()
