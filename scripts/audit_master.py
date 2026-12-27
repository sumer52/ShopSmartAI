"""Write the actual normalized catalog audit (counts and source metadata, no user data)."""
import argparse,json
from pathlib import Path
from backend import master
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',default='docs/catalog-audit.json');args=ap.parse_args()
 if not master.ready():raise SystemExit('Migrate catalog first')
 data=master.dataset_statistics()
 data['audit_at']=master.now()
 with master.transaction() as c:
  data['attribute_definitions']=dict(master.q(c,'SELECT id,name FROM attribute_definitions ORDER BY id').fetchall())
  data['classification_review_reasons']=dict(master.q(c,'SELECT reason,COUNT(*) FROM classification_review_queue GROUP BY reason').fetchall())
  data['brand_evidence']=dict(master.q(c,'SELECT COALESCE(brand_evidence,\'not recorded\'),COUNT(*) FROM product_classifications GROUP BY brand_evidence').fetchall())
  data['currencies']=dict(master.q(c,'SELECT currency,COUNT(*) FROM products GROUP BY currency').fetchall())
  data['total_attributes']=master.q(c,'SELECT COUNT(*) FROM product_attribute_values').fetchone()[0]
 p=Path(args.output);p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 print('Audit written:',p,'products:',data['total_products'],'categories:',data['category_count'],'attributes:',data['total_attributes'])
if __name__=='__main__':main()
