import unittest
from backend.engine import local_extract,rank
from backend.catalog import category,number
class Tests(unittest.TestCase):
 def test_budget(self):
  p=local_extract('Laptop under ₹60,000 for coding',{},['Laptops']);self.assertEqual(p['budget'],60000);self.assertEqual(p['category'],'Laptops')
 def test_followup(self):
  p=local_extract('30k',{'category':'Smartphones'},['Smartphones']);self.assertEqual(p['budget'],30000);self.assertEqual(p['category'],'Smartphones')
 def test_category(self):self.assertEqual(category('Wireless ANC headphones'),'Headphones')
 def test_bad_price(self):self.assertIsNone(number('unknown'))
 def test_budget_and_requirements(self):
  def product(i,price,ram):return dict(id=str(i),name='Model '+str(i),brand='Test',price=price,currency='INR',specs={'ram_gb':ram} if ram else {})
  result=rank([product(1,55000,'16'),product(2,65000,'32'),product(3,38000,'8'),product(4,40000,None)],{'budget':60000,'required':{'ram_gb':16},'priorities':['battery']})
  self.assertEqual([r['id'] for r in result],['1']);self.assertIn('battery',result[0]['unknown'])
 def test_unknown_score(self):
  r=rank([dict(id='1',name='A',brand='',price=1,currency='INR',specs={})],{'priorities':['camera']});self.assertIsNone(r[0]['match_score'])
if __name__=='__main__':unittest.main()
