import unittest
from backend.taxonomy import classify,extract,quality_flags
from backend.shopping import target
MIXED='https://www.kaggle.com/datasets/prothomeshmistry/amazon-electronics-and-accessories-2025'
FASHION='https://www.kaggle.com/datasets/shivamb/fashion-clothing-products-catalog'
def product(title,old='Other',source=MIXED,specs=None):
 return {'name':title,'category':old,'source':source,'specs':specs or {}}

class TaxonomyV33Tests(unittest.TestCase):
 def test_incidental_mentions_are_not_primary_products(self):
  cases=[
   ('2-Pin Flexible Male-Female Socket, Flat Wire, Extension Cord','Other','Computer Accessories'),
   ('24 Shades Super Soft Color Pencils Flat Tin Box','Other','Books & Stationery'),
   ('Bosch 24 Inch Flat Blade Wiper Blade','Other','Automotive'),
   ('Sounce Xiaomi Mi Band Watch Silicone Strap Band Bracelet','Other','Computer Accessories'),
   ('Energizer Lithium Coin Batteries for Watches','Other','Computer Accessories'),
   ('Samsung EVO Plus 128GB Micro SDXC w/SD Adaptor','Smartphones','Computer Accessories'),
   ('TPU Soft Back Cover for Samsung Galaxy M36 5G | Full Camera Protection','Cameras','Computer Accessories'),
   ('Tempered Glass Camera Lens Protector for OnePlus','Cameras','Computer Accessories'),
   ('Desk Calendar Standing Desk Calendar','Furniture','Books & Stationery'),
   ('Vegan PU Leather Desk Mat','Furniture','Books & Stationery'),
   ('Metal Bar Paperweight for Office Table','Other','Books & Stationery'),
   ('Rapid HV Glue for adhesion of MDF, Furniture','Furniture','Tools & Hardware'),
   ('Adjustable Mobile Stand for Desk','Furniture','Computer Accessories'),
   ('LCD Writing Tablet with Stylus Pen','Tablets','Books & Stationery'),
   ('Magnetic Charging Cable for Smart Watch','Smartwatches','Computer Accessories'),
   ('Wall Mounting Bracket/Stand for CCTV Security Camera','Cameras','Computer Accessories'),
   ('PVC Square Junction Box for CCTV Cameras','Cameras','Computer Accessories'),
   ('Dummy CCTV Dome Camera with Flashing Red LED Light','Cameras','Computer Accessories'),
   ('Lens Wipes Pre-Moistened Lens Cleaning Wipes','Cameras','Computer Accessories'),
   ('Cover for OnePlus Pad Lite 11 inch Cover Case','Tablets','Computer Accessories'),
   ('Smart Case for Apple iPad Air 11 Inch M2','Tablets','Computer Accessories'),
   ('Foldable Tablet Stand Holder Compatible for Desk','Tablets','Computer Accessories'),
   ('iPad 5th Gen 9.7 inch Tempered Glass | Screen Protector','Tablets','Computer Accessories'),
   ('High-Speed 500GB Portable External Hard Drive - 2-in-1 Tablet','Tablets','Computer Accessories'),
   ('Lithium-ion Rechargeable Battery for DSLR Camera','Cameras','Computer Accessories'),
   ('Ultra SDHC UHS-I Card 32GB for DSLR Cameras','Cameras','Computer Accessories'),
   ('Twin Cool Dual Head Portable USB Powered Fan','Furniture','Appliances'),
   ('Wired Earphones with Mic Phone/Tablet Compatible','Smartphones','Headphones'),
   ('Phone Holster for Men Belt Clip Pouch for iPhone 14 Plus','Smartphones','Computer Accessories'),
   ('USB Type C to HDMI Ultra High Speed Cord for Laptop MacBook Pro','Other','Computer Accessories'),
   ('USB C to VGA Adapter for Monitor MacBook Pro iPad Chromebook','Laptops','Computer Accessories'),
   ('Logitech Signature M650 Wireless Mouse - for Medium Sized Hands, Bluetooth, PC/Mac/Chromebook','Laptops','Computer Accessories'),
   ('Ayurvedic Tablet-50 Tab (Pack Of 2)','Tablets','Beauty & Personal Care'),
  ]
  for title,source_category,expected in cases:
   with self.subTest(title=title):
    self.assertEqual(classify(product(title,source_category))[1],expected)
 def test_genuine_primary_products_preserved(self):
  cases=[('adidas Men Fluidglow Running Shoe','Other','Footwear'),('Women White Solid Top','Fashion & Accessories','Clothing'),('Premium Analog Watch with Steel Strap','Watches','Watches'),('Samsung Galaxy Tab S9 S Pen in-Box | 128GB RAM 8GB','Books & Stationery','Tablets'),('Redmi Pad 2 Wi-Fi + Cellular Active Pen Support 11 inch Display','Books & Stationery','Tablets'),('Solid Wooden Study Table','Furniture','Furniture'),('Paperback novel','Books & Stationery','Books'),('Professional ballpoint pen','Books & Stationery','Stationery')]
  for title,old,expected in cases:
   with self.subTest(title=title):
    self.assertEqual(classify(product(title,old))[2 if expected in ('Books','Stationery') else 1],expected)
 def test_conflicting_colour_is_unavailable_not_overwritten(self):
  for title,value in [('Shoetopia Women Peach-Coloured Solid Thong Flip-Flops','Red'),('ether Women Cream-Coloured Solid Peep Toe Flats','Red'),('Men Multicoloured Printed Thong Flip-Flops','Red'),('Women Black Textured Flats','Red')]:
   p=product(title,'Fashion & Accessories',FASHION,{'color':value})
   self.assertNotIn('colour',extract(p,'Footwear','Shoes'))
   self.assertTrue(any('colour conflicts' in f for f in quality_flags(p)))
   self.assertEqual(p['specs']['color'],value)
 def test_valid_colours_retained(self):
  for title,value in [('Men Red Running Shoes','Red'),('Men Navy Blue Shoes','Blue'),('Women Off-White & Pink Shoes','Pink'),('Women Black & Yellow Shoes','Yellow'),('Men Tan Brown Shoes','Brown')]:
   p=product(title,'Fashion & Accessories',FASHION,{'color':value})
   self.assertEqual(extract(p,'Footwear','Shoes')['colour']['value'],value)
 def test_rice_grain_distinguished_from_processed_food(self):
  src='https://www.kaggle.com/datasets/promptcloud/flipkart-products-dataset'
  for title,expected in [('Tamil Ponni Boiled Rice (1 kg)','Rice'),('Puffed Rice (250 g)','Rice Products'),('Thick Poha (500 g)','Rice Products')]:
   p=product(title,'Rice & Rice Products',src,{'catalog_category':'Rice & Rice Products'})
   self.assertEqual(classify(p)[3],expected)
  self.assertEqual(target('rice under ₹500')[:2],('Groceries','Rice'))
  self.assertEqual(target('puffed rice under ₹500'),('Groceries',None,'puffed rice'))
 def test_books_are_explicit_type(self):
  self.assertEqual(target('books under ₹2000')[:2],('Books & Stationery','Books'))

if __name__=='__main__':unittest.main()
