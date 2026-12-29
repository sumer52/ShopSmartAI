"""Offline provider-ready feed loader. No retailer traffic or credentials."""
import argparse,json
from pathlib import Path
from backend import retailer

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('jsonl',type=Path)
    p.add_argument('--confirm-source-authorization',action='store_true',required=True)
    p.add_argument('--init-storage',action='store_true')
    args=p.parse_args()
    if args.init_storage:retailer.init_storage()
    with args.jsonl.open(encoding='utf8') as f:
        batch=[]
        for line in f:
            if len(line)>100000:raise ValueError('Oversized feed line')
            if not line.strip():continue
            batch.append(json.loads(line))
            if len(batch)==500:
                print(json.dumps(retailer.ingest(batch,authorization_confirmed=True)));batch=[]
        if batch:print(json.dumps(retailer.ingest(batch,authorization_confirmed=True)))
if __name__=='__main__':main()
