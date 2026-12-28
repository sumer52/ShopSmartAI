"""Read-only original-to-current catalogue classification evidence.
Requires both the retained private original SQLite and the isolated core copy.
Does not export raw products, links, reviews or restricted original rows.
"""
import argparse,sqlite3,json
from pathlib import Path
def main():
 p=argparse.ArgumentParser();p.add_argument('original');p.add_argument('core');p.add_argument('report');a=p.parse_args()
 with sqlite3.connect(Path(a.core).absolute().as_uri()+'?mode=ro',uri=True) as c:
  c.execute("ATTACH DATABASE ? AS original",(Path(a.original).absolute().as_uri()+'?mode=ro',))
  q="""SELECT oc.name,opc.product_type,nc.name,npc.product_type,count(*)
       FROM product_classifications npc JOIN categories nc ON nc.id=npc.category_id
       JOIN original.product_classifications opc ON opc.product_id=npc.product_id
       JOIN original.categories oc ON oc.id=opc.category_id
       WHERE oc.name<>nc.name OR opc.product_type<>npc.product_type
       GROUP BY 1,2,3,4 ORDER BY count(*) DESC,1,2,3,4"""
  transitions=[{'before_category':a1,'before_type':b,'after_category':d,'after_type':e,'count':n} for a1,b,d,e,n in c.execute(q)]
  total=c.execute('SELECT count(*) FROM products').fetchone()[0]
  if total!=45650 or c.execute("SELECT count(*) FROM product_sources WHERE dataset_id='PromptCloudHQ/flipkart-products'").fetchone()[0]:raise ValueError('Use an isolated 45,650-record core archive')
  if c.execute('SELECT count(*) FROM products p JOIN original.products o ON o.id=p.id WHERE p.payload=o.payload').fetchone()[0]!=total:raise ValueError('Core payload mismatch with retained original')
  brands=c.execute('SELECT count(DISTINCT brand_id) FROM product_classifications WHERE brand_id IS NOT NULL').fetchone()[0]
  attrs=c.execute('SELECT count(DISTINCT attribute_id),count(*) FROM product_attribute_values').fetchone()
  distrib=[{'category':cat,'product_count':count} for cat,count in c.execute('SELECT c.name,count(*) FROM product_classifications pc JOIN categories c ON c.id=pc.category_id GROUP BY c.name ORDER BY count(*) DESC,c.name')]
  covered=[{'category':cat,'attribute':attr,'products':n} for cat,attr,n in c.execute('SELECT c.name,av.attribute_id,count(DISTINCT av.product_id) FROM product_attribute_values av JOIN product_classifications pc ON pc.product_id=av.product_id JOIN categories c ON c.id=pc.category_id GROUP BY 1,2 ORDER BY 1,3 DESC,2')]
 report={'products':total,'unique_recorded_brands':brands,'distinct_attribute_definitions_with_values':attrs[0],'attribute_values':attrs[1],'category_count':len(distrib),'changed_unique_category_or_type':sum(x['count'] for x in transitions),'changed_unique_category':sum(x['count'] for x in transitions if x['before_category']!=x['after_category']),'category_distribution':distrib,'attribute_distribution':covered,'transition_distribution':transitions,'scope':'isolated retained core archive; source originals not independently verified'}
 Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2))
 print({k:v for k,v in report.items() if not isinstance(v,list)})
if __name__=='__main__':main()
