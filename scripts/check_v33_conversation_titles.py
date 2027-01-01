"""Check actual conversation outputs against explicitly observed false-positive
title patterns. This is a regression detector, not a human relevance metric."""
import argparse,json,re
from pathlib import Path
BAD={
 'Footwear':r'flat (?:wire|blade|tin)|extension cord|paint brush|daily planner|wiper blade',
 'Watches':r'coin batter|button cell batter|watch charger|screen guard|strap band',
 'Smartphones':r'phone holster|phone pouch|micro\s?sd|memory card|guru music|back case cover|charging cable for',
 'Laptops':r'usb type c to hdmi|usb c to vga|converter cable|wireless mouse|laptop sleeve|laptop bag|charger for laptop',
 'Cameras':r'back cover|lens protector|mounting bracket|junction box|dummy camera|dummy cctv|lens wipes|lens cleaning|sdhc|sdxc|rechargeable battery for|capture card',
 'Furniture':r'desk mat|desk calendar|paperweight|glue for adhesion|powered fan|mobile stand',
 'Tablets':r'cover case|case cover|tempered glass|screen protector|tablet stand|writing tablet|external hard drive|stylus pen',
 'Smartwatches':r'charging cable|screen guard|charger cable|strap band',
}
def evaluate(cases):
 findings=[];inspected=0;cases_with_matches=0
 for c in cases:
  matched=False
  for turn in c['turns']:
   for p in turn['products']:
    inspected+=1;matched=True
    pattern=BAD.get(c['category'])
    criteria=turn.get('criteria') or {}
    if c['category']=='Books & Stationery' and criteria.get('product_type')=='Books':pattern=r'pen knife|ballpoint pen|marker pen|gel pen|stationery'
    if c['category']=='Groceries' and criteria.get('product_type')=='Rice':pattern=r'rice paste|rice powder|puffed rice|poha|rice flour'
    if pattern and re.search(pattern,p['name'],re.I):findings.append({'case_id':c['id'],'query':c['query'],'product_id':p['id'],'title':p['name'],'source':p['source'],'pattern':pattern})
  cases_with_matches+=matched
 return {'cases':len(cases),'cases_with_matches':cases_with_matches,'returned_product_occurrences':inspected,'known_title_contradictions':len(findings),'findings':findings,'scope':'observed false-positive patterns only; not human judgments or exhaustive relevance'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('transcripts');p.add_argument('report');a=p.parse_args()
 result=evaluate(json.loads(Path(a.transcripts).read_text()))
 Path(a.report).write_text(json.dumps(result,ensure_ascii=False,indent=2));print(result)
 raise SystemExit(bool(result['known_title_contradictions']))
