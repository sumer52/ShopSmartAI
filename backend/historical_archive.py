"""Read-only inventory provenance, not a current product-price feed."""
import os
from backend import master
def status():
 with master.transaction() as c:
  if os.getenv('DATABASE_URL'):
   ready=master.q(c,"SELECT to_regclass('public.retailer_archive_variants_v45') IS NOT NULL").fetchone()[0]
  else:
   ready=master.q(c,"SELECT 1 FROM sqlite_master WHERE name='retailer_archive_variants_v45'").fetchone()
  if not ready:return {'status':'not imported','total':0,'sources':[]}
  rows=master.q(c,'SELECT s.source_url,s.license,s.published_on,v.category,COUNT(*),COUNT(v.historical_price),COUNT(v.product_url) FROM retailer_archive_variants_v45 v JOIN retailer_archive_sources_v45 s ON s.source_id=v.source_id GROUP BY s.source_url,s.license,s.published_on,v.category ORDER BY v.category,s.source_url').fetchall()
  sources=[dict(zip(['source','license','published_on','category','variants','historical_prices','recorded_product_urls'],r)) for r in rows]
  return {'status':'historical facts only','total':sum(s['variants'] for s in sources),'sources':sources,'active_offer_count':0,'note':'Source-specific variant identities. Not merged into active recommendations, not live offers, and URL reachability and availability are unverified.'}
