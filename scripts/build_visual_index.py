"""Build an offline CLIP index only from currently permitted stored source images."""
import argparse,base64
from pathlib import Path
import numpy as np
from backend import master,visual,evidence
from backend.evidence_policy import access

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 with master.transaction() as c:
  rows=master.q(c,'SELECT id,sha256,image_base64,license FROM evidence_images ORDER BY id LIMIT ?',(evidence.MAX_IMAGES+1,)).fetchall()
 rows=[r for r in rows if access(r[3])]
 if not rows or len(rows)>evidence.MAX_IMAGES:raise SystemExit('No eligible images or index too large')
 vectors=[];cache={}
 for i,h,b,l in rows:
  if h not in cache:cache[h]=visual.vector(base64.b64decode(b),a.model)
  vectors.append(cache[h])
 np.savez_compressed(a.output,ids=np.array([r[0] for r in rows]),hashes=np.array([r[1] for r in rows]),vectors=np.stack(vectors),model_sha256=np.array(visual.digest(a.model)))
 print('Indexed',len(rows),'associations;',len(cache),'distinct source images;',a.output)
if __name__=='__main__':main()
