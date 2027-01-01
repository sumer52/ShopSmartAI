"""Reproducible owner-only ABO image and manufacturer-chart import.

Requires locally downloaded official ABO listings, image metadata and JPEGs.
Only an explicit, reviewed exact marketplace-ID mapping is accepted. No
source data is downloaded at application runtime. No price/stock changes.
"""
import argparse, hashlib, json, gzip, csv
from pathlib import Path
from backend import evidence,master
from scripts.import_external_sources import asin

ABO='https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/images/small/'
CREDIT='Amazon.com / Amazon Berkeley Objects (ABO), CC BY 4.0; resized, metadata stripped'
CHART_LICENSE='published factual measurement references; no general content redistribution rights asserted'

# Reviewed source identity and product variant. Shared listing images are
# illustrative across variants, never independent SKU recognition evidence.
PRODUCTS={
 'B077TGBB72':'06d65aa234fb791d05e6b6b5',
 'B01DN8TEA2':'63b88a6ea22bf6ef3d5a1b1e',
 'B00O869QUC':'e9786b128cda7c71765b7590',
 'B07DHK5DHN':'2d84cfe81830935d6a3da3b5',
 'B00NTCH52W':'4a511ac164f81d1352a09845',
 'B01DN8TCEU':'08feced307880dccc9550b53',
 'B015OW3M1W':'61ead467f3fa4d53d02b9f9f',
 'B00NTCHCU2':'bad0273279b161b47bde9a18',
 'B077TD1JRS':'93d3669301595ab26698bb7c',
 'B01DN8TB5U':'c60a4e353d75d6c94317ae74',
}

def charts():
 def points(pid,author,url,system,sizes,cm):
  assert len(sizes)==len(cm)
  return {'product_id':pid,'source_url':url,'license':CHART_LICENSE,'author':author,'scope':'brand_guidance','size_system':system,'measurement_type':'foot','unit':'cm','rows':[{'size':str(s),'ranges':{'foot_length':[v,v]}} for s,v in zip(sizes,cm)]}
 a='https://www.adidas.co.uk/help/size_charts/men-shoes'
 sizes=[3.5,4,4.5,5,5.5,6,6.5,7,7.5,8,8.5,9,9.5,10,10.5,11,11.5,12,12.5,13,13.5,14,14.5,15,16,17,18,19]
 cm=[22.1,22.5,22.9,23.3,23.8,24.2,24.6,25,25.5,25.9,26.3,26.7,27.1,27.6,28,28.4,28.8,29.3,29.7,30.1,30.5,31,31.4,31.8,32.6,33.5,34.3,35.2]
 # Official chart covers adult men's and women's shoes; exclude children/unknown gender.
 ids=['6d1ac71cb625e769e0c8916b','77acbb3dca828ee54ee91917','7087640eed71d14dafacf29e','36d9a90eea3d6a58be8e56cb','bc7fbce75bde6cfbd13824ff','1010685c45906d1b21b22bc7']
 out=[points(pid,'adidas',a,'UK',sizes,cm) for pid in ids]
 # Nike published *foot length*, not the CM/JP shoe label. Converted inches to cm.
 inches=[8+3/16,8+5/16,8.5,8+11/16,8+13/16,9,9+3/16,9+5/16,9.5,9+11/16,9+13/16,10,10+3/16,10+5/16,10.5,10+11/16,10+13/16,11,11+3/16,11+5/16,11.5,11+11/16,11+13/16,12,12+3/16,12+5/16,12.5,12+11/16]
 out.append(points('766708cb9a9216ec44b56823','Nike','https://www.nike.com/gb/size-fit/womens-footwear','US women',[3.5+i*.5 for i in range(len(inches))],[round(x*2.54,2) for x in inches]))
 def body(pid,author,url,labels,values,convert=False):
  def span(a,b):return [round(a*2.54,2),round(b*2.54,2)] if convert else [a,b]
  return {'product_id':pid,'author':author,'source_url':url,'license':CHART_LICENSE,'scope':'brand_guidance','size_system':'Alpha (regular)','measurement_type':'body','unit':'cm','rows':[{'size':label,'ranges':{k:span(v[i],v[i+1]) for k,v in values.items()}} for i,label in enumerate(labels)]}
 # Only regular product labels. Do not infer tall or plus variants.
 out.append(body('4627617b9359fbb54de0e0eb','adidas','https://www.adidas.co.uk/help/size_charts/men-pants_shorts',['XS','S','M','L','XL','2XL','3XL'],{'waist':[71,74,80,88,96,106,119,132],'hip':[82,85,91,99,107,116,125,135]}))
 # Correct exact disjoint published bounds (do not fill chart gaps).
 for row,w,h in zip(out[-1]['rows'],[(71,74),(75,80),(81,88),(89,96),(97,106),(107,119),(120,132)],[(82,85),(86,91),(92,99),(100,107),(108,116),(117,125),(126,135)]):row['ranges']={'waist':w,'hip':h}
 labels=['XXS','XS','S','M','L','XL','XXL','3XL','4XL']
 out.append(body('3431caf1e1c7ba2879d4b13f','Nike','https://www.nike.com/gb/size-fit/mens-tops-alpha',labels,{'chest':[28.1,31.5,35,37.5,41,44,48.5,53.5,58,63],'waist':[22.5,25.5,29,32,35,38,43,47.5,52.5,57],'hip':[28.5,31.5,35,37.5,41,44,47,50.5,53.5,58.5]},True))
 out.append(body('33d956a847d8041a3ee95227','Nike','https://www.nike.com/gb/size-fit/womens-tops-alpha',labels[:7],{'chest':[27.5,29.5,32.5,35.5,38,41,44.5,48.5],'waist':[21.25,23.5,26,29,31.5,34.5,38.5,42.5],'hip':[30.5,33,35.5,38.5,41,44,47,50]},True))
 return out

def build(root):
 listings={};n=0
 for path in sorted((root/'listings').glob('listings_*.json.gz')):
  with gzip.open(path,'rt') as f:
   for line in f:
    n+=1;r=json.loads(line)
    if r.get('item_id') in PRODUCTS:listings[r['item_id']]=r
 if n!=147702 or set(listings)!=set(PRODUCTS):raise ValueError('Incomplete official ABO catalogue')
 images={}; ids={i for r in listings.values() for i in [r['main_image_id'],*r.get('other_image_id',[])]}
 with gzip.open(root/'images.csv.gz','rt') as f:
  for r in csv.DictReader(f):
   if r['image_id'] in ids:images[r['image_id']]=r['path']
 manifest={'images':[],'size_charts':charts()};provenance=[]
 for key,pid in PRODUCTS.items():
  product=master.get_product(pid)
  if not product or asin(product['product_url'])!=key:raise ValueError('Product link mismatch '+pid)
  r=listings[key]
  for i in dict.fromkeys([r['main_image_id'],*r.get('other_image_id',[])]):
   path=root/'photos'/ (i+'.jpg')
   if i not in images or not path.is_file():raise ValueError('Missing image '+i)
   source=ABO+images[i];digest=hashlib.sha256(path.read_bytes()).hexdigest()
   manifest['images'].append({'product_id':pid,'file':'photos/'+path.name,'source_url':source,'license':'CC BY 4.0','author':CREDIT})
   provenance.append({'product_id':pid,'asin':key,'catalog_title':product['name'],'source_market':r.get('domain_name'),'source_titles':r.get('item_name'),'image_id':i,'source_url':source,'sha256':digest})
 return manifest,{'listings_scanned':n,'exact_products':len(PRODUCTS),'distinct_photo_ids':len(ids),'image_associations':len(provenance),'images':provenance,'size_charts':manifest['size_charts'],'source':'https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/README.md','license':'CC BY 4.0 (ABO images); factual manufacturer charts only','notes':'Exact ASIN; documented cross-market listing photos; shared imagery is not variant confirmation. No prices or reviews changed.'}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('--report',type=Path,required=True);p.add_argument('--confirm-source-rights',action='store_true');p.add_argument('--allow-postgres',action='store_true')
 a=p.parse_args()
 import os
 if not a.confirm_source_rights or (os.getenv('DATABASE_URL') and not a.allow_postgres) or (not os.getenv('DATABASE_URL') and not os.getenv('SQLITE_FILE')):raise SystemExit('Specify isolated owner catalogue, confirm rights and explicitly allow PostgreSQL if intended.')
 m,report=build(a.root)
 report['before']=evidence.counts();report['after']=evidence.import_manifest(evidence.Manifest.model_validate(m),a.root)
 a.report.write_text(json.dumps(report,indent=2,ensure_ascii=False))
 print({k:v for k,v in report.items() if k not in ('images','size_charts')})
if __name__=='__main__':main()
