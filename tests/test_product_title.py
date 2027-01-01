"""Readable display titles: raw spec blobs -> title + chips + model code."""
import unittest

from backend.product_title import annotate_product, display_name, parse_product_title
from backend.purchase import select as purchase_select

RAW = ('ASUS Vivobook 15,13th Gen,Intel Core i7-13620H(Intel UHD iGPU/16GB RAM/'
       '1TB SSD/FHD/15.6"/60Hz/Backlit Keyboard/42Whr/Windows 11/'
       'M365 Basic (1Year)*/Office Home 2024/Quiet Blue/1.7 Kg)X1502VA-BQ1298WS')
EXPECTED_SPECS = ['Intel UHD iGPU', '16GB RAM', '1TB SSD', '15.6" FHD 60Hz',
                  'Backlit Keyboard', '42 Wh', 'Windows 11',
                  'M365 Basic (1 Year)*', 'Office Home 2024', 'Quiet Blue',
                  '1.7 kg']


class ScreenshotTitleTests(unittest.TestCase):
    def test_exact_screenshot_title(self):
        parsed = parse_product_title('Select ' + RAW)
        self.assertEqual(parsed['display_title'],
                         'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H')
        self.assertEqual(parsed['title_specs'], EXPECTED_SPECS)
        self.assertEqual(parsed['model_code'], 'X1502VA-BQ1298WS')
        # Raw title preserved verbatim (including the chat action word
        # when that is what was parsed); nothing invented or dropped.
        self.assertEqual(parsed['raw_title'], 'Select ' + RAW)

    def test_without_select_prefix_same_result(self):
        parsed = parse_product_title(RAW)
        self.assertEqual(parsed['display_title'],
                         'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H')
        self.assertEqual(parsed['title_specs'], EXPECTED_SPECS)
        self.assertEqual(parsed['model_code'], 'X1502VA-BQ1298WS')
        self.assertEqual(parsed['raw_title'], RAW)


class GeneralParserTests(unittest.TestCase):
    def test_comma_specs_and_processor(self):
        parsed = parse_product_title(
            'HP Laptop 15s, Intel Core i5-1235U, 16GB RAM, 512GB SSD, '
            '15.6 inch FHD Display, Windows 11, Silver')
        self.assertEqual(parsed['display_title'],
                         'HP Laptop 15s — Intel Core i5-1235U')
        self.assertEqual(parsed['title_specs'],
                         ['16GB RAM', '512GB SSD', '15.6 inch FHD Display',
                          'Windows 11', 'Silver'])
        self.assertIsNone(parsed['model_code'])

    def test_parenthesis_specs_and_trailing_model_code(self):
        parsed = parse_product_title(
            'Samsung Galaxy S24 5G (8GB RAM, 256GB Storage, 50MP Camera, '
            '4000mAh Battery) SM-S928B')
        self.assertEqual(parsed['display_title'], 'Samsung Galaxy S24 5G')
        self.assertEqual(parsed['title_specs'],
                         ['8GB RAM', '256GB Storage', '50MP Camera',
                          '4000mAh Battery'])
        self.assertEqual(parsed['model_code'], 'SM-S928B')

    def test_dash_separated_specs(self):
        parsed = parse_product_title(
            'Lenovo IdeaPad Slim 3 - AMD Ryzen 5 5500U - 8GB RAM - '
            '512GB SSD - Windows 11')
        self.assertEqual(parsed['display_title'],
                         'Lenovo IdeaPad Slim 3 — AMD Ryzen 5 5500U')
        self.assertEqual(parsed['title_specs'],
                         ['8GB RAM', '512GB SSD', 'Windows 11'])

    def test_short_readable_titles_unchanged(self):
        for title in ('Sony WH-1000XM5 Wireless Noise Cancelling Headphones',
                      'Atomic Habits by James Clear',
                      'Apple iPhone 13 Pro'):
            parsed = parse_product_title(title)
            self.assertEqual(parsed['display_title'], title)
            self.assertEqual(parsed['title_specs'], [])
            self.assertIsNone(parsed['model_code'])

    def test_thousands_comma_is_not_a_separator(self):
        parsed = parse_product_title(
            'Mixer Grinder 750W, 3 Jars, 18,000 RPM Motor, Black')
        self.assertEqual(parsed['display_title'], 'Mixer Grinder 750W')
        self.assertIn('18,000 RPM Motor', parsed['title_specs'])

    def test_no_invented_specs_and_empty_input(self):
        self.assertEqual(parse_product_title('')['display_title'], '')
        self.assertEqual(parse_product_title(None)['title_specs'], [])
        parsed = parse_product_title("Men's Cotton T-Shirt, Pack of 3, Black, Size L")
        self.assertEqual(parsed['display_title'], "Men's Cotton T-Shirt")
        self.assertEqual(parsed['title_specs'], ['Pack of 3', 'Black', 'Size L'])


class AnnotateTests(unittest.TestCase):
    def test_annotate_preserves_name_and_raw_title(self):
        product = {'id': 'x', 'name': RAW, 'model': None}
        annotate_product(product)
        self.assertEqual(product['name'], RAW)
        self.assertEqual(product['raw_title'], RAW)
        self.assertEqual(product['display_title'],
                         'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H')
        self.assertEqual(product['title_specs'], EXPECTED_SPECS)
        self.assertEqual(product['model_code'], 'X1502VA-BQ1298WS')
        self.assertEqual(display_name(product), product['display_title'])

    def test_compatibility_model_not_promoted_to_model_code(self):
        product = {'name': 'Ambrane Power Bank, 10000mAh, Fast Charging, Black',
                   'model': 'SM-S928B', 'model_is_compatibility': True}
        annotate_product(product)
        self.assertIsNone(product['model_code'])

    def test_purchase_payload_carries_display_fields(self):
        info = purchase_select({'id': 'x', 'name': RAW, 'price': 1,
                                'currency': 'INR', 'product_url': ''})
        self.assertEqual(info['name'], RAW)
        self.assertEqual(info['raw_title'], RAW)
        self.assertEqual(info['display_title'],
                         'ASUS Vivobook 15 (13th Gen) — Intel Core i7-13620H')
        self.assertEqual(info['title_specs'], EXPECTED_SPECS)
        self.assertEqual(info['model_code'], 'X1502VA-BQ1298WS')


if __name__ == '__main__':
    unittest.main()
