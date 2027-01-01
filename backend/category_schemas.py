"""Category schemas, supported filters and product validation for the 27
live ShopSmart AI categories (2026-12-30 all-category audit).

Data-support honesty: the local catalog (catalog/local.sqlite) is empty
(0 bytes) in this worktree, so filter support is declared from (a) the
attributes backend/taxonomy.extract() actually produces per category and
(b) the staging inventory evidence
(ShopSmartAI_all_27_categories_inventory_20261230.csv: has_normalized_attrs
/ has_numeric_attrs per category). Six categories had ZERO normalized
attributes in staging -- Automotive, Baby Care, Services & Plans,
Sports & Fitness, Tools & Hardware, Toys & Games -- so their schemas below
define the explicit attribute contract to populate, `supported` is False,
and filters_for() only returns filters whose attribute is actually
available when the caller passes available_attrs. No filter is invented
for data the catalog does not carry; missing values are unknown, never 0.

Source ingestion contract (all sources): every record keeps provenance
(source dataset, source category, original ID, raw specs); typed fields are
validated on ingest (backend.identity.spec_anomalies) and unit-normalized
only for unambiguous units (taxonomy.unit_for); rotated/impossible values
are quarantined as unknown, never guess-corrected or swapped back.
"""
from backend.identity import (IMPLAUSIBLE_FLOOR_INR, accessory_evidence,
                              identity_mismatch, normalize_brand,
                              primary_identity, spec_anomalies)

# Filter types: range (numeric min/max), select (facet values),
# boolean, text (free-text match).
def _f(fid, label, ftype):
    return {'id': fid, 'label': label, 'type': ftype}


_PRICE = _f('price', 'Price (₹)', 'range')
_BRAND = _f('brand', 'Brand', 'select')
_RATING = _f('rating', 'Rating', 'range')
_SUBTYPE = _f('product_type', 'Type', 'select')
_COLOUR = _f('colour', 'Colour', 'select')
_GENDER = _f('gender', 'Gender', 'select')
_SIZE = _f('size', 'Size', 'select')
_MATERIAL = _f('material', 'Material', 'select')


def _schema(subtypes, mandatory, optional, filters, follow_ups,
            comparison, floor, positive, exclusions, supported=True,
            notes=''):
    return {'subtypes': subtypes, 'mandatory_attrs': mandatory,
            'optional_attrs': optional, 'filters': filters,
            'follow_ups': follow_ups, 'comparison_attrs': comparison,
            'price_floor_inr': floor,
            'identity': {'positive': positive,
                         'accessory_exclusions': exclusions},
            'supported': supported, 'notes': notes}


CATEGORY_SCHEMAS = {
    'Appliances': _schema(
        ['Air Conditioners', 'Refrigerators', 'Washing Machines', 'Microwaves',
         'Air Fryers', 'Vacuum Cleaners', 'Mixers', 'Water Purifiers', 'Fans'],
        ['product_type', 'capacity'],
        ['energy_rating', 'power_w', 'colour', 'warranty'],
        [_PRICE, _BRAND, _SUBTYPE, _f('capacity_l', 'Capacity (L)', 'range'),
         _f('energy_rating', 'Energy rating', 'select'),
         _f('power_w', 'Power (W)', 'range')],
        ['Which appliance type?', 'What capacity/size do you need?',
         'Any energy-rating preference?'],
        ['price', 'capacity_l', 'energy_rating', 'power_w', 'warranty'],
        None,
        ['air conditioner', 'refrigerator', 'washing machine', 'microwave',
         'air fryer', 'vacuum cleaner', 'mixer grinder', 'water purifier', 'fan'],
        ['remote holder', 'replacement remote', 'remote control for',
         'fridge cover', 'refrigerator stand', 'stabilizer'],
        notes='33 staging records; remote/holder accessories excluded by identity guard.'),
    'Automotive': _schema(
        ['Wiper Blades', 'Car Accessories', 'Tyres', 'Batteries'],
        ['product_type', 'vehicle_compatibility'],
        ['size', 'brand'],
        [_PRICE, _BRAND, _SUBTYPE],
        ['Which vehicle/part do you need?'],
        ['price', 'product_type'],
        None,
        ['wiper blade', 'car accessory', 'tyre'],
        ['toy car', 'model car'],
        supported=False,
        notes='1 staging record, zero normalized attributes; do not imply wide automotive coverage. Explicit attrs to populate: product_type, vehicle_compatibility, size.'),
    'Baby Care': _schema(
        ['Diapers', 'Wipes', 'Baby Food', 'Baby Bath & Skin Care'],
        ['product_type', 'size', 'pack_count'],
        ['age_range', 'weight_range_kg', 'net_weight_g'],
        [_PRICE, _BRAND, _SUBTYPE, _SIZE],
        ['What size/age?', 'How many in a pack?'],
        ['price', 'size', 'pack_count'],
        None,
        ['diapers', 'baby wipes', 'baby food'],
        ['adult diapers'],
        supported=False,
        notes='2 staging records, zero normalized attributes; diapers unified here (also seen under Beauty & Personal Care). Explicit attrs to populate: size, pack_count, weight_range_kg.'),
    'Beauty & Personal Care': _schema(
        ['Skincare', 'Hair Care', 'Makeup', 'Fragrance', 'Soap',
         'Soaps & Body Wash', 'Oral Care', 'Shaving Needs'],
        ['product_type', 'quantity'],
        ['skin_type', 'hair_type', 'quantity_ml', 'net_weight_g'],
        [_PRICE, _BRAND, _SUBTYPE,
         _f('quantity_ml', 'Quantity (ml)', 'range'),
         _f('net_weight_g', 'Net weight (g)', 'range'),
         _f('skin_type', 'Skin type', 'select')],
        ['Skin/hair type?', 'What quantity?'],
        ['price', 'quantity_ml', 'net_weight_g'],
        None,
        ['face wash', 'shampoo', 'lipstick', 'perfume', 'soap', 'sunscreen'],
        ['ring light', 'diapers', 'makeup light'],
        notes='Diapers canonicalize to Baby Care; ring lights are photography accessories.'),
    'Books & Stationery': _schema(
        ['Books', 'Stationery', 'Writing Boards', 'Office Accessories'],
        ['product_type'],
        ['author', 'language', 'format', 'colour'],
        [_PRICE, _BRAND, _SUBTYPE, _COLOUR],
        ['Book or stationery?', 'Any author/language preference?'],
        ['price', 'product_type'],
        None,
        ['paperback', 'hardcover', 'novel', 'ballpoint pen', 'gel pen',
         'fountain pen', 'pencil', 'notebook', 'stapler'],
        ['apple pencil', 'stylus pen', 'digital stylus', 'lcd writing tablet is a writing board'],
        notes='Apple Pencil/digital stylus is a Computer Accessories stylus, not stationery. 484/509 staging brands missing (unknown, not invented).'),
    'Cameras': _schema(
        ['Mirrorless Cameras', 'DSLR Cameras', 'Action Cameras', 'CCTV Cameras',
         'Camcorders'],
        ['product_type', 'sensor_or_resolution'],
        ['rear_camera_mp', 'lens', 'video_resolution', 'colour'],
        [_PRICE, _BRAND, _SUBTYPE,
         _f('rear_camera_mp', 'Megapixels', 'range')],
        ['Mirrorless, DSLR, action or CCTV?', 'Video or stills priority?'],
        ['price', 'rear_camera_mp', 'product_type'],
        IMPLAUSIBLE_FLOOR_INR['Cameras'],
        ['mirrorless camera', 'dslr camera', 'action camera', 'cctv camera',
         'camcorder'],
        ['camera case', 'lens protector', 'tripod', 'dummy camera',
         'capture card', 'camera cover'],
        notes='87/93 staging brands missing; camera-type facets required, brand certainty not implied.'),
    'Clothing': _schema(
        ['T-Shirts', 'Shirts', 'Jeans', 'Dresses', 'Trousers', 'Kurtis',
         'Kurtas', 'Sarees', 'Jackets', 'Skirts', 'Shorts', 'Innerwear'],
        ['product_type', 'gender', 'size'],
        ['colour', 'material', 'fit', 'pattern', 'occasion', 'sleeve_type',
         'neck_type'],
        [_PRICE, _BRAND, _SUBTYPE, _GENDER, _SIZE, _COLOUR, _MATERIAL,
         _f('fit', 'Fit', 'select'), _f('pattern', 'Pattern', 'select'),
         _f('occasion', 'Occasion', 'select')],
        ['For whom?', 'What size?', 'Colour/material preference?'],
        ['price', 'material', 'fit', 'colour'],
        None,
        ['t-shirt', 'shirt', 'jeans (garment)', 'dress', 'trousers', 'kurta',
         'saree', 'jacket', 'underwear', 'trunks'],
        ['backpack', 'handbag', 'calvin klein jeans (brand word)'],
        notes='Actual garment noun wins over brand words (Calvin Klein Jeans backpack is a bag). No RAM/storage/display filters: those are device filters.'),
    'Computer Accessories': _schema(
        ['Keyboards', 'Mice', 'Monitors', 'Chargers', 'Cables', 'Speakers',
         'Storage Devices', 'Device Accessories', 'Watch Accessories',
         'Printers', 'Stylus', 'Cooling Fans', 'Capture Cards',
         'Gaming Accessories', 'Power Accessories', 'Photography Accessories'],
        ['product_type', 'compatibility'],
        ['colour', 'connection_type', 'capacity'],
        [_PRICE, _BRAND, _SUBTYPE, _COLOUR],
        ['What device is it for?', 'Wired or wireless?'],
        ['price', 'product_type', 'compatibility'],
        None,
        ['keyboard', 'mouse', 'monitor', 'charger', 'cable', 'speaker',
         'ssd', 'printer', 'stylus', 'case fan', 'capture card', 'power bank'],
        ['laptop (genuine device)', 'smartphone (genuine device)'],
        notes='Legitimate accessory home. Genuine laptops/phones found here reclassify to their device category after reviewed migration.'),
    'Fashion Accessories': _schema(
        ['Bags', 'Jewellery', 'Sunglasses', 'Belts', 'Wallets', 'Scarves',
         'Caps', 'Socks', 'Footwear Accessories'],
        ['product_type', 'gender'],
        ['colour', 'material', 'size', 'pattern', 'occasion'],
        [_PRICE, _BRAND, _SUBTYPE, _GENDER, _COLOUR, _MATERIAL, _SIZE],
        ['For whom?', 'Colour/material preference?'],
        ['price', 'material', 'colour'],
        None,
        ['backpack', 'handbag', 'wallet', 'sunglasses', 'belt', 'jewellery',
         'shoe liners'],
        ['smartwatch', 'face wash', 'underwear', 'electronic counter'],
        notes='Garmin smartwatch, face wash, underwear and tally counters leaked in here in staging; identity guard separates them.'),
    'Footwear': _schema(
        ['Running Shoes', 'Sports Shoes', 'Sneakers', 'Formal Shoes',
         'Sandals', 'Slippers', 'Boots', 'Shoes'],
        ['product_type', 'gender', 'size'],
        ['colour', 'material', 'closure_type', 'sole_material', 'occasion'],
        [_PRICE, _BRAND, _SUBTYPE, _GENDER, _SIZE, _COLOUR, _MATERIAL,
         _f('closure_type', 'Closure', 'select')],
        ['For whom?', 'Shoe size (UK)?', 'Running, formal or casual?'],
        ['price', 'material', 'closure_type', 'sole_material'],
        50,
        ['running shoes', 'sneakers', 'sandals', 'slippers', 'boots', 'loafers'],
        ['shoe liners', 'insoles', 'shoe polish', 'shoe rack', 'shoe laces'],
        notes='Shoe liners/insoles/shoe care are Footwear Accessories, not Shoes. No device spec filters.'),
    'Furniture': _schema(
        ['Sofas', 'Chairs', 'Tables', 'Beds', 'Lap Desks'],
        ['product_type', 'material'],
        ['dimensions', 'colour'],
        [_PRICE, _BRAND, _SUBTYPE, _MATERIAL, _COLOUR],
        ['Which room/use?', 'Size constraints?'],
        ['price', 'material', 'dimensions'],
        200,
        ['sofa', 'chair', 'table', 'bed', 'mattress', 'lapdesk'],
        ['lapdesk for couch/sofa (use context, not a sofa)', 'desk organizer',
         'table clock'],
        notes='6 staging records only; primary object beats usage context.'),
    'Groceries': _schema(
        ['Rice', 'Rice Products', 'Tea', 'Coffee', 'Juice', 'Biscuits',
         'Milk', 'Cooking Oil', 'Groceries'],
        ['product_type', 'pack_quantity'],
        ['net_weight_g', 'quantity_ml', 'pack_size'],
        [_PRICE, _BRAND, _SUBTYPE,
         _f('net_weight_g', 'Net weight (g)', 'range'),
         _f('quantity_ml', 'Quantity (ml)', 'range')],
        ['What pack size/quantity?'],
        ['price', 'net_weight_g', 'quantity_ml'],
        None,
        ['rice', 'tea', 'coffee', 'juice', 'biscuits', 'milk', 'cooking oil'],
        ['rice cooker', 'tea kettle'],
        notes='₹1 historical prices flagged, never presented as live prices; unit/pack quantity required for value comparison.'),
    'Headphones': _schema(
        ['Headphones', 'Earphones', 'Earbuds'],
        ['product_type', 'connection_type'],
        ['noise_cancellation', 'battery_life_h', 'colour', 'driver_size'],
        [_PRICE, _BRAND, _SUBTYPE,
         _f('connection_type', 'Wired/Wireless', 'select'),
         _f('noise_cancellation', 'Noise cancellation', 'boolean'),
         _f('battery_life_h', 'Battery life (h)', 'range'), _COLOUR],
        ['Over-ear, in-ear or earbuds?', 'Noise cancellation needed?'],
        ['price', 'battery_life_h', 'noise_cancellation', 'connection_type'],
        IMPLAUSIBLE_FLOOR_INR['Headphones'],
        ['headphones', 'earphones', 'earbuds', 'neckband', 'tws'],
        ['monitor with headphone output', 'gadget organizer pouch',
         'ear pads', 'headphone case', 'charging case alone'],
        notes='Compatibility/feature mentions (headphone output/jack) are not personal audio.'),
    'Home & Kitchen': _schema(
        ['Cookware', 'Kitchen Tools', 'Home Decor', 'Cleaning',
         'Appliance Accessories', 'Household Supplies'],
        ['product_type'],
        ['material', 'colour', 'capacity_l', 'quantity_ml'],
        [_PRICE, _BRAND, _SUBTYPE, _MATERIAL, _COLOUR],
        ['Kitchen, cleaning or decor?'],
        ['price', 'material', 'capacity_l'],
        None,
        ['cookware', 'dinner set', 'scrub sponge', 'cleaner', 'remote holder'],
        ['power strip (power accessory)', 'air conditioner'],
        notes='Power strips are Power Accessories; ₹1 records flagged.'),
    'Laptops': _schema(
        ['Laptops', 'Gaming Laptops', 'Chromebooks', 'MacBooks'],
        ['processor', 'ram_gb', 'storage_gb', 'screen_inches'],
        ['graphics_card', 'weight_kg', 'refresh_rate_hz', 'operating_system',
         'storage_type', 'colour', 'warranty'],
        [_PRICE, _BRAND, _f('ram_gb', 'RAM (GB)', 'range'),
         _f('storage_gb', 'Storage (GB)', 'range'),
         _f('screen_inches', 'Screen size (in)', 'range'),
         _f('processor', 'Processor', 'select'),
         _f('graphics_card', 'Graphics card', 'select'),
         _f('weight_kg', 'Weight (kg)', 'range'),
         _f('refresh_rate_hz', 'Refresh rate (Hz)', 'range')],
        ['Main use: coding, gaming, office, college?',
         'Minimum RAM/storage?', 'Portability/weight preference?'],
        ['price', 'processor', 'ram_gb', 'storage_gb', 'screen_inches',
         'weight_kg', 'graphics_card'],
        IMPLAUSIBLE_FLOOR_INR['Laptops'],
        ['laptop', 'macbook', 'chromebook', 'thinkpad', 'ideapad', 'vivobook',
         'omnibook', 'yoga slim'],
        ['laptop bag', 'laptop sleeve', 'laptop stand', 'mouse pad',
         'cooling pad', 'laptop stickers', 'backpack'],
        notes='Rank by verified CPU/RAM/storage/weight, never by low historical price alone. 16,903/17,031 staging ratings missing (unknown). Title-vs-normalized storage conflicts flagged, not guessed.'),
    'Other': _schema(
        ['Unclassified'],
        ['product_type'],
        [],
        [_PRICE, _SUBTYPE],
        ['What kind of product is this?'],
        ['price'],
        None,
        [],
        [],
        supported=False,
        notes='Discovery bucket, not a recommendation category: contains desktops, cameras, landlines, batteries in staging. Supported identities reclassify out; unresolved stays Unclassified with provenance preserved.'),
    'Other Electronics': _schema(
        ['Desktops', 'Feature Phones', 'Landline Phones', 'Batteries',
         'Counters', 'Soundbars', 'Game Controllers', 'MP3 Players',
         'Converters'],
        ['product_type'],
        ['colour', 'capacity', 'compatibility'],
        [_PRICE, _BRAND, _SUBTYPE, _COLOUR],
        ['What kind of device?'],
        ['price', 'product_type'],
        None,
        ['desktop computer', 'mac mini', 'feature phone', 'landline phone',
         'batteries', 'soundbar', 'game controller'],
        ['smartphone', 'laptop', 'smartwatch'],
        notes='Meaningful subdivisions (Desktops/Feature Phones/Landline/Batteries) instead of one generic type.'),
    'Pet Supplies': _schema(
        ['Dog Food', 'Cat Food', 'Dog Treats', 'Cat Treats', 'Pet Food'],
        ['species', 'product_type', 'pack_quantity'],
        ['net_weight_g', 'quantity_ml'],
        [_PRICE, _BRAND, _SUBTYPE,
         _f('net_weight_g', 'Net weight (g)', 'range')],
        ['Dog or cat?', 'Food or treats?', 'Pack size?'],
        ['price', 'net_weight_g'],
        None,
        ['dog food', 'cat food', 'dog treats', 'cat treats'],
        ['human food'],
        notes='30 staging records, all ratings missing; no broad pet-inventory claim.'),
    'Services & Plans': _schema(
        ['Protection Plans', 'Extended Warranty', 'Insurance Plans'],
        ['plan_type', 'duration', 'covered_product'],
        ['coverage', 'provider'],
        [_PRICE, _SUBTYPE],
        ['For which product?', 'How long should coverage last?'],
        ['price', 'duration', 'coverage'],
        None,
        ['extended warranty (standalone)', 'protection plan',
         'accidental damage protection'],
        ['printer with included warranty', 'tv with warranty',
         'laptop with warranty'],
        supported=False,
        notes='130 staging records, zero normalized attributes. Physical product with included warranty is the product, not a plan. Explicit attrs to populate: plan_type, duration_months, covered_category, coverage.'),
    'Smartphones': _schema(
        ['Smartphones'],
        ['ram_gb', 'storage_gb', 'screen_inches', 'battery_mah'],
        ['rear_camera_mp', 'front_camera_mp', 'network', 'charging_w',
         'refresh_rate_hz', 'display_type', 'colour', 'processor'],
        [_PRICE, _BRAND, _f('ram_gb', 'RAM (GB)', 'range'),
         _f('storage_gb', 'Storage (GB)', 'range'),
         _f('battery_mah', 'Battery (mAh)', 'range'),
         _f('screen_inches', 'Screen size (in)', 'range'),
         _f('rear_camera_mp', 'Rear camera (MP)', 'range'),
         _f('network', 'Network (4G/5G)', 'select'),
         _f('refresh_rate_hz', 'Refresh rate (Hz)', 'range'), _COLOUR],
        ['Camera, battery, gaming or display priority?',
         'Minimum RAM/storage?', '5G needed?'],
        ['price', 'ram_gb', 'storage_gb', 'battery_mah', 'rear_camera_mp',
         'screen_inches', 'refresh_rate_hz'],
        IMPLAUSIBLE_FLOOR_INR['Smartphones'],
        ['smartphone', 'iphone', 'galaxy', 'redmi', 'realme', 'narzo',
         'oneplus', 'pixel'],
        ['watch strap', 'charging cable', 'phone case', 'armband',
         'power bank', 'earbuds', 'feature phone', 'keypad phone'],
        notes='Accessories and feature phones separated; rotated source spec columns quarantined (display/battery/camera/OS), never swapped back.'),
    'Smartwatches': _schema(
        ['Smartwatches', 'Fitness Bands'],
        ['product_type', 'display'],
        ['battery_life_h', 'colour', 'strap_material', 'watch_type'],
        [_PRICE, _BRAND, _SUBTYPE, _COLOUR,
         _f('battery_life_h', 'Battery life (h)', 'range'),
         _f('strap_material', 'Strap material', 'select')],
        ['Calling/health-tracking features needed?', 'Strap preference?'],
        ['price', 'battery_life_h', 'strap_material'],
        IMPLAUSIBLE_FLOOR_INR['Smartwatches'],
        ['smartwatch', 'fitness band', 'garmin forerunner', 'colorfit'],
        ['watch strap', 'watch band', 'watch charger', 'screen guard'],
        notes='Genuine smartwatches also appear under Fashion Accessories / Sports & Fitness in staging; analog/digital watches stay in Watches.'),
    'Sports & Fitness': _schema(
        ['Yoga Mats', 'Dumbbells', 'Exercise Equipment', 'Cricket',
         'Football', 'Badminton'],
        ['product_type', 'sport_or_activity'],
        ['material', 'size', 'weight_kg', 'colour'],
        [_PRICE, _BRAND, _SUBTYPE],
        ['Which sport/activity?'],
        ['price', 'product_type'],
        None,
        ['yoga mat', 'dumbbell', 'cricket bat', 'football', 'badminton racket'],
        ['pc case fan', 'smartphone with esports display', 'smartwatch',
         'digital watch'],
        supported=False,
        notes='36 staging records, zero normalized attributes. Sport/esports wording is a use case, not the product type. Explicit attrs to populate: sport_or_activity, material, size, weight_kg.'),
    'Tablets': _schema(
        ['Tablets'],
        ['ram_gb', 'storage_gb', 'screen_inches'],
        ['battery_mah', 'network', 'colour', 'processor', 'display_type'],
        [_PRICE, _BRAND, _f('ram_gb', 'RAM (GB)', 'range'),
         _f('storage_gb', 'Storage (GB)', 'range'),
         _f('screen_inches', 'Screen size (in)', 'range'),
         _f('network', 'Wi-Fi/Cellular', 'select'), _COLOUR],
        ['Wi-Fi or cellular?', 'Pen support needed?', 'Screen size?'],
        ['price', 'ram_gb', 'storage_gb', 'screen_inches', 'battery_mah'],
        IMPLAUSIBLE_FLOOR_INR['Tablets'],
        ['tablet', 'ipad', 'galaxy tab', 'redmi pad'],
        ['tablet case', 'tablet stand', 'lcd writing tablet',
         'ayurvedic tablets', 'stylus alone'],
        notes='Included pen/accessory mentions do not exclude a genuine tablet.'),
    'Televisions': _schema(
        ['Televisions'],
        ['screen_inches', 'resolution'],
        ['display_type', 'refresh_rate_hz', 'smart_tv', 'connectivity',
         'warranty'],
        [_PRICE, _BRAND, _f('screen_inches', 'Screen size (in)', 'range'),
         _f('resolution', 'Resolution', 'select'),
         _f('display_type', 'Display type', 'select'),
         _f('refresh_rate_hz', 'Refresh rate (Hz)', 'range')],
        ['Screen size?', '4K/smart features needed?'],
        ['price', 'screen_inches', 'resolution', 'display_type',
         'refresh_rate_hz'],
        IMPLAUSIBLE_FLOOR_INR['Televisions'],
        ['smart tv', 'led tv', 'oled tv', 'qled tv', 'television'],
        ['tv wall mount', 'tv remote alone', 'tv cover', 'stabilizer',
         'monitor'],
        notes='Bundled remote/warranty mentions keep a genuine TV a TV.'),
    'Tools & Hardware': _schema(
        ['Adhesives', 'Drills', 'Hand Tools', 'Craft Supplies'],
        ['product_type'],
        ['material', 'power_w', 'quantity_ml', 'net_weight_g'],
        [_PRICE, _BRAND, _SUBTYPE],
        ['What job is it for?'],
        ['price', 'product_type'],
        None,
        ['drill', 'glue', 'adhesive', 'heat transfer paper'],
        [],
        supported=False,
        notes='2 staging records (adhesives), zero normalized attributes; heat-transfer paper may be craft supplies. Explicit attrs to populate: product_type, material, power_w, quantity. No mass discard.'),
    'Toys & Games': _schema(
        ['Board Games', 'Puzzles', 'Toys', 'Soft Toys'],
        ['product_type', 'age_range'],
        ['material', 'colour'],
        [_PRICE, _BRAND, _SUBTYPE],
        ['Age group?', 'Board game, puzzle or toy?'],
        ['price', 'product_type', 'age_range'],
        None,
        ['board game', 'puzzle', 'soft toy', 'toy'],
        ['batteries for toys', 'gaming finger sleeves', 'video capture card'],
        supported=False,
        notes='33 staging records, zero normalized attributes. Titles mentioning toys/games do not make batteries or gaming hardware toys. Explicit attrs to populate: age_range, material.'),
    'Watches': _schema(
        ['Analog Watches', 'Digital Watches', 'Watches'],
        ['watch_type'],
        ['colour', 'dial_colour', 'strap_material', 'movement_type',
         'gender', 'material'],
        [_PRICE, _BRAND, _SUBTYPE, _GENDER, _COLOUR,
         _f('strap_material', 'Strap material', 'select'),
         _f('movement_type', 'Movement', 'select')],
        ['Analog or digital?', 'Strap preference?'],
        ['price', 'movement_type', 'strap_material'],
        50,
        ['analog watch', 'digital watch', 'wristwatch'],
        ['smartwatch', 'fitness band', 'watch strap alone'],
        notes='Genuine smartwatches separate to Smartwatches; no inferred fashion brand.'),
}

# Categories whose staging records carried zero normalized attributes.
ZERO_NORMALIZED_ATTR_CATEGORIES = (
    'Automotive', 'Baby Care', 'Services & Plans', 'Sports & Fitness',
    'Tools & Hardware', 'Toys & Games')

_DEVICE_CATEGORIES = {'Smartphones', 'Laptops', 'Tablets', 'Televisions',
                      'Smartwatches', 'Cameras', 'Headphones', 'Appliances'}


def schema_for(category):
    """Schema dict for an exact live category name, or None if unknown."""
    return CATEGORY_SCHEMAS.get(category)


def filters_for(category, available_attrs=None):
    """Only filters supported by data.

    With available_attrs (iterable of attribute ids present in the current
    result set / catalog), a filter is returned only when its id is
    available; 'price'/'product_type' count as available only if listed.
    Without it, the schema's declared supported filters are returned."""
    schema = schema_for(category)
    if schema is None:
        return []
    filters = list(schema['filters'])
    if available_attrs is None:
        return filters
    available = set(available_attrs)
    return [f for f in filters if f['id'] in available]


def _present(product, key):
    if key == 'brand':
        return normalize_brand(product.get('brand')) is not None
    if key in ('image', 'images'):
        return bool(product.get('image') or product.get('images'))
    if key == 'rating':
        return product.get('rating') is not None
    if key == 'review_count':
        return product.get('review_count') is not None or \
            (product.get('specs') or {}).get('review_count') is not None
    if product.get(key) not in (None, ''):
        return True
    aliases = {'screen_inches': ('display', 'screen_size_inches'),
               'battery_mah': ('battery',), 'rear_camera_mp': ('camera',),
               'processor': ('cpu_name', 'cpu'), 'colour': ('color',),
               'quantity': ('quantity_ml', 'net_weight_g', 'pack_size'),
               'pack_quantity': ('pack_size', 'net_weight_g', 'quantity_ml'),
               'capacity': ('capacity_l',), 'model': ('model_number',)}
    for src in (product.get('attributes') or {}, product.get('specs') or {}):
        v = next((src[k] for k in (key, *aliases.get(key, ()))
                  if src.get(k) not in (None, '')), None)
        if isinstance(v, dict):
            if v.get('value') not in (None, '') or v.get('number') is not None:
                return True
        elif v not in (None, ''):
            return True
    return False


def validate_product(category, product):
    """Validate one record against its category schema + identity guard.

    Returns {valid, issues, uncertain, candidate_category, candidate_type,
    confidence}. Semantics:
    - valid=False: hard failure (identity mismatch/accessory in a device
      category, missing/non-positive/₹1/implausible price, quarantined
      spec anomaly, missing name). Excluded from strict recommendations.
    - uncertain=True: identity cannot be confirmed for a strict category,
      or a hard failure needs human review. Also excluded from strict
      recommendations; preserved in the review queue with raw values.
    - Missing brand/model/image/specs/rating/review_count are recorded as
      'unknown:' issues only -- unknown is not zero and does not by itself
      invalidate (79.8% of staging ratings and all review counts are
      missing; treating that as failure would empty the catalog)."""
    product = product or {}
    schema = schema_for(category)
    issues = []
    hard = False
    uncertain = False
    name = str(product.get('name') or '').strip()
    product_type = product.get('product_type')
    ident = primary_identity(name, category, product_type)
    candidate_category = ident['candidate_category'] if ident else None
    candidate_type = ident['candidate_type'] if ident else None
    confidence = ident['confidence'] if ident else None

    if schema is None:
        issues.append(f'unknown_category:{category!r} is not one of the 27 live categories')
        hard = uncertain = True
    if not name:
        issues.append('missing:name (identity cannot be verified)')
        hard = uncertain = True

    mismatch = identity_mismatch(name, category, product_type) if name else None
    if mismatch:
        issues.append(
            f"identity_mismatch: primary item is {mismatch['candidate_category']}/"
            f"{mismatch['candidate_type']}, not {category}"
            f"{'/' + product_type if product_type else ''} ({mismatch['reason']})")
        hard = True
        uncertain = True
    elif category in _DEVICE_CATEGORIES and name and \
            accessory_evidence(name):
        issues.append('identity_mismatch: accessory evidence in a device category ('
                      + '; '.join(accessory_evidence(name)) + ')')
        hard = True
        uncertain = True
    elif category in _DEVICE_CATEGORIES and name and not ident:
        # No positive primary-object evidence for a strict device category:
        # review queue, not strict recommendations. Dedicated device
        # datasets (laptop/smartphone specs) count as evidence.
        specs = product.get('specs') or {}
        if not (specs.get('ram_gb') or specs.get('cpu_name') or
                specs.get('processor')):
            issues.append('uncertain_identity: no positive primary-object '
                          'evidence for strict category ' + str(category))
            uncertain = True
    if category == 'Other':
        issues.append('uncertain_identity: Other/Unclassified is a discovery '
                      'bucket, not a strict recommendation category')
        uncertain = True

    # Price: missing/non-positive/₹1/implausible flagged, never repriced.
    price = product.get('price')
    try:
        price_val = float(price) if price is not None else None
    except (TypeError, ValueError):
        price_val = None
    currency = str(product.get('currency') or 'INR').upper()
    if price_val is None:
        issues.append('missing:price (unknown, not zero)')
        hard = uncertain = True
    elif price_val <= 0:
        issues.append(f'implausible_price:{price_val:g} is non-positive')
        hard = uncertain = True
    elif currency == 'INR' and price_val == 1:
        issues.append('implausible_price:₹1 historical record; unverified, '
                      'not a live price and not guess-corrected')
        hard = uncertain = True
    elif currency == 'INR' and schema and schema['price_floor_inr'] and \
            price_val < schema['price_floor_inr']:
        issues.append(f"implausible_price:₹{price_val:g} is below the "
                      f"{category} floor ₹{schema['price_floor_inr']}")
        hard = uncertain = True

    # Rating/review sanity: out-of-range values are quarantined as unknown,
    # never displayed as fact (missing stays unknown, handled below).
    for key, lo, hi in (('rating', 0, 5), ('review_count', 0, None)):
        val = product.get(key)
        if val is not None:
            try:
                num = float(val)
            except (TypeError, ValueError):
                issues.append(f'spec_anomaly:{key}={val!r} is not numeric; quarantined as unknown')
                hard = uncertain = True
            else:
                if num < lo or (hi is not None and num > hi):
                    issues.append(f'spec_anomaly:{key}={num:g} outside valid range '
                                  f'{lo}-{hi if hi is not None else "inf"}; quarantined as unknown')
                    hard = uncertain = True

    # Typed spec anomalies (rotated columns, conflicts, impossible units).
    anomalies = spec_anomalies(dict(product, category=category))
    if anomalies:
        issues.extend(anomalies)
        hard = True
        uncertain = True

    # Unknowns: recorded, not zero, not invalidating on their own.
    for key, label in (('brand', 'brand'), ('model', 'model'),
                       ('image', 'image'), ('rating', 'rating'),
                       ('review_count', 'review_count')):
        if not _present(product, key):
            issues.append(f'unknown:{label} not recorded (unknown, not zero)')
    if schema:
        missing_mandatory = [a for a in schema['mandatory_attrs']
                             if a != 'product_type' and not _present(product, a)]
        if missing_mandatory:
            issues.append('unknown:mandatory attrs not recorded: '
                          + ', '.join(missing_mandatory))
    if not (product.get('specs') or product.get('attributes')):
        issues.append('unknown:specs not recorded')

    return {'valid': not hard, 'issues': issues, 'uncertain': uncertain,
            'candidate_category': candidate_category,
            'candidate_type': candidate_type, 'confidence': confidence}


# Subtype families that may be compared with each other. Types in different
# families (or different categories) are never comparison-compatible:
# laptop != smartphone != clothing/footwear/appliance, earbuds != over-ear
# is same-family personal audio but flagged by subtype in the UI layer.
_TYPE_FAMILIES = [
    {'Headphones', 'Earphones', 'Earbuds'},
    {'Smartwatches', 'Fitness Bands'},
    {'Analog Watches', 'Digital Watches', 'Watches'},
    {'Laptops', 'Gaming Laptops', 'Chromebooks', 'MacBooks'},
    {'Mirrorless Cameras', 'DSLR Cameras', 'Action Cameras', 'CCTV Cameras',
     'Camcorders', 'Cameras'},
    {'Running Shoes', 'Sports Shoes', 'Sneakers', 'Formal Shoes', 'Sandals',
     'Slippers', 'Boots', 'Shoes'},
]


def _family(product_type):
    for fam in _TYPE_FAMILIES:
        if product_type in fam:
            return fam
    return None


def comparison_compatible(a, b):
    """True only for same category + same subtype family, with no identity
    mismatch on either side. Unknown type within a real category is
    compatible; Other/Unclassified never is."""
    a, b = a or {}, b or {}
    cat_a, cat_b = a.get('category'), b.get('category')
    if not cat_a or cat_a != cat_b or cat_a == 'Other':
        return False
    for p in (a, b):
        if identity_mismatch(str(p.get('name') or ''), cat_a,
                             p.get('product_type')):
            return False
    type_a, type_b = a.get('product_type'), b.get('product_type')
    if not type_a or not type_b or type_a == type_b:
        return True
    fam_a, fam_b = _family(type_a), _family(type_b)
    if fam_a is not None or fam_b is not None:
        return fam_a is not None and fam_a is fam_b
    return False
