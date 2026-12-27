"""Recommender quality checks against a populated local catalog (no AI calls)."""
import os,time
from backend.catalog import find
from backend.assistant import chat
from backend.product_search import search_catalog

def check():
    cases=[
      ('dress',lambda:search_catalog('dress',category='Fashion & Accessories',budget=2000),lambda r:r['category']=='Fashion & Accessories' and 'dress' in r['name'].lower() and r['price']<=2000,True),
      ('misspelled phone model',lambda:search_catalog('iphon 13',limit=4),lambda r:'iphone 13' in r['name'].lower() and r['category']=='Smartphones' and not any(x in r['name'].lower() for x in ('pro max','case','power bank')),True),
      ('nonexistent model',lambda:search_catalog('iPhone 99'),lambda r:False,False),
      ('coding laptop with RAM',lambda:chat('Find laptop under ₹60000 for coding with 16 GB RAM',{})['products'],lambda r:r['category']=='Laptops' and r['price']<=60000 and float(r['specs'].get('ram_gb',0))>=16,True),
      ('chat dress',lambda:chat('Find a dress under ₹2000',{})['products'],lambda r:'dress' in r['name'].lower() and r['price']<=2000,True)
    ]
    for name,run,relevant,expect_rows in cases:
        started=time.perf_counter();rows=run()
        assert bool(rows)==expect_rows,name+' unexpected result count'
        stored={p['id']:p for p in find(ids=[r['id'] for r in rows],limit=len(rows))} if rows else {}
        assert all(r['id'] in stored and stored[r['id']]['price']==r['price'] and relevant(r) for r in rows),name+' failed evidence validation'
        print(f'{name}: {len(rows)} records; relevant@k={sum(map(relevant,rows))}/{len(rows)}; {(time.perf_counter()-started)*1000:.1f} ms')
if __name__=='__main__':
    if os.getenv('DATABASE_URL'):raise SystemExit('Use a local staging catalog, not production.')
    check()
