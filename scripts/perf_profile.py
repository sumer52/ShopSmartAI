"""Local synthetic performance profile for laptop-scale catalog paths.

Builds an isolated SQLite catalog (17k laptop-like rows + phones,
footwear, iPhone accessories and filler to ~26k rows; live catalog is
45,650 rows on Neon/Render, so live scans are proportionally larger)
and times the paths that timed out on staging 2026-12-30:
search q=laptop, strict Laptops browse, facets/count for q=laptop,
HP-exclusion laptop chat, iPhone 15 case/screen-protector/lens-protector
chat/search, distinct cold variants (different budget/brand exclusion
after caches cleared, and sequentially after a first chat), first
search/chat after startup prewarm (_warm_cache_now), and 5 concurrent
q=laptop searches. Cold = caches cleared; warm = immediate repeat.

Usage: python scripts/perf_profile.py [--keep-db PATH]
No live DB, network or secrets are touched.
"""
import argparse, os, resource, statistics, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def build_rows():
    rows = []
    n = 0

    def fx(name, cat, price, brand='', specs=None, rating=None):
        nonlocal n
        n += 1
        rows.append(dict(
            id=f'{n:024x}', name=name, category=cat, brand=brand,
            price=price, currency='INR', specs=specs or {},
            source='https://www.kaggle.com/datasets/example/fixture',
            license='CC0', snapshot='2025', product_url='', rating=rating))

    brands = [('HP', 'Pavilion'), ('Dell', 'Inspiron'), ('Lenovo', 'IdeaPad'),
              ('Asus', 'Vivobook'), ('Acer', 'Aspire'), ('MSI', 'Modern'),
              ('Apple', 'MacBook Air')]
    cpus = ['Intel Core i3', 'Intel Core i5', 'Intel Core i7',
            'AMD Ryzen 5', 'AMD Ryzen 7']
    colours = ['Silver', 'Black', 'Grey', 'Blue']
    for i in range(17000):
        brand, model = brands[i % len(brands)]
        cpu = cpus[i % len(cpus)]
        ram = (8, 16, 16, 32)[i % 4]
        storage = (256, 512, 512, 1024)[i % 4]
        # Every 10th row is a colour variant of the previous model.
        series = 1000 + (i - 1 if i % 10 == 9 else i)
        colour = colours[(i + (1 if i % 10 == 9 else 0)) % len(colours)]
        fx(f'{brand} {model} {series} Laptop {cpu} {ram}GB RAM '
           f'{storage}GB SSD 15.6 inch Windows 11 {colour}',
           'Laptops', 24990 + (i * 37) % 95000, brand,
           {'ram_gb': str(ram), 'storage_gb': str(storage),
            'cpu_name': cpu, 'screen_inches': '15.6',
            'operating_system': 'Windows 11'},
           rating=3.5 + (i % 15) / 10 if i % 3 else None)
    for i in range(1400):
        brand = ('Samsung', 'Vivo', 'Redmi', 'Realme')[i % 4]
        fx(f'{brand} Galaxy M{10 + i % 40} Smartphone {4 + i % 3 * 2}GB RAM '
           f'{64 * (1 + i % 3)}GB Storage 50 MP camera Black',
           'Smartphones', 6999 + (i * 53) % 30000, brand,
           {'ram_gb': '8', 'storage_gb': '128', 'rear_camera_mp': '50'})
    fx('Lava A2 Dark Blue Keypad Phone Dual SIM', 'Smartphones', 1132,
       'Lava', {'ram_gb': '4'})
    fx('Lava A2 Blue Keypad Phone Dual SIM', 'Smartphones', 1132, 'Lava')
    fx('Lava A3 Keypad Phone Dual SIM Black', 'Smartphones', 1099, 'Lava')
    for i in range(800):
        fx(f'Running Shoes Sports Sneakers Size UK {6 + i % 6} Black {i}',
           'Footwear', 499 + (i * 29) % 4000, 'SportCo')
    fx('Lakme Absolute Matte Lip Colour Crimson', 'Footwear', 400, 'Lakme')
    for i in range(60):
        fx(f'Back Cover Case for iPhone 15 Silicone Shockproof {i}',
           'Fashion Accessories', 149 + i * 7, 'CaseCo')
    for i in range(40):
        fx(f'Camera Lens Protector Case Cover for iPhone 15 {i}',
           'Fashion Accessories', 99 + i * 3, 'LensCo')
    for i in range(20):
        fx(f'Tempered Glass Screen Protector for iPhone 15 {i}',
           'Fashion Accessories', 129 + i * 5, 'GlassCo')
    fx('Apple iPhone 15 128GB Storage Smartphone', 'Smartphones', 69999,
       'Apple')
    for i in range(6000):
        fx(f'Everyday Grocery Staple Pack {i} 500g', 'Groceries',
           45 + i % 900, 'GrainCo')
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep-db', default='')
    args = ap.parse_args()
    tmp = None
    if args.keep_db:
        db = args.keep_db
    else:
        tmp = tempfile.TemporaryDirectory()
        db = tmp.name + '/db.sqlite'
    os.environ.update(DATABASE_URL='', SQLITE_FILE=db,
                      GROQ_API_KEY='', TAVILY_API_KEY='')
    from backend.catalog import ingest, transaction
    from backend import master, identity
    from backend.shopping import shopping_chat

    t0 = time.perf_counter()
    rows = build_rows()
    ingest(rows)
    master.migrate()
    # Simulate stored pollution like live Neon (lip colour in Footwear).
    with transaction() as c:
        cid = master.q(c, "SELECT id FROM categories WHERE name='Footwear'"
                       ).fetchone()[0]
        sub = master.q(c, 'SELECT id FROM subcategories WHERE category_id=? '
                          'LIMIT 1', (cid,)).fetchone()[0]
        master.q(c, "UPDATE product_classifications SET category_id=?,"
                    "subcategory_id=?,product_type='Shoes',"
                    "product_type_key='shoes' WHERE product_id IN "
                    "(SELECT id FROM products WHERE name LIKE "
                    "'Lakme Absolute Matte Lip Colour%')", (cid, sub))
    print(f'fixture: {len(rows)} rows built+migrated in '
          f'{time.perf_counter() - t0:.1f}s')

    def clear_all():
        master.clear_cache()
        for fn in vars(identity).values():
            if hasattr(fn, 'cache_clear'):
                fn.cache_clear()

    def timed(label, fn, reps=3):
        clear_all()
        cold = []
        for _ in range(1):
            t = time.perf_counter(); out = fn(); cold.append(time.perf_counter() - t)
        warm = []
        for _ in range(reps):
            t = time.perf_counter(); out = fn(); warm.append(time.perf_counter() - t)
        detail = ''
        if isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], int):
            detail = f'total={out[1]} first={out[0][0]["name"][:48] if out[0] else None!r}'
        elif isinstance(out, dict) and 'products' in out:
            detail = (f"count={out.get('matching_count')} "
                      f"top={[p['name'][:36] for p in out['products'][:3]]}")
        elif isinstance(out, dict) and 'count' in out:
            detail = f"count={out['count']}"
        elif isinstance(out, int):
            detail = f'count={out}'
        print(f'{label:44s} cold={cold[0]*1000:8.0f}ms '
              f'warm_p50={statistics.median(warm)*1000:8.0f}ms '
              f'warm_max={max(warm)*1000:8.0f}ms {detail}')
        return out

    timed('search q=laptop (paginated)',
          lambda: master.paginated({'q': 'laptop', 'currency': 'INR'}, 1, 24))
    timed('strict browse Laptops',
          lambda: master.paginated({'category': 'Laptops', 'currency': 'INR'}, 1, 24))
    timed('facets q=laptop',
          lambda: master.facets({'q': 'laptop', 'currency': 'INR'}))
    timed('count q=laptop',
          lambda: master.count_matches({'q': 'laptop', 'currency': 'INR'}))
    timed('recommend laptops excl HP <=60000',
          lambda: master.recommend({'category': 'Laptops', 'currency': 'INR',
                                    'exclude_brands': ['HP'],
                                    'max_price': 60000}))
    timed('chat HP exclusion laptop',
          lambda: shopping_chat('HP nahi chahiye, laptop dikhao under 60000'))
    timed('search q=iPhone 15 case',
          lambda: master.paginated({'q': 'iPhone 15 case', 'currency': 'INR'}, 1, 24))
    timed('chat iPhone 15 case',
          lambda: shopping_chat('iPhone 15 case'))
    timed('browse Smartphones price_asc',
          lambda: master.paginated({'category': 'Smartphones',
                                    'currency': 'INR', 'sort': 'price_asc'}, 1, 24))
    timed('browse Footwear price_asc',
          lambda: master.paginated({'category': 'Footwear',
                                    'currency': 'INR', 'sort': 'price_asc'}, 1, 24))

    # Distinct cold variants: a different budget/brand must not pay
    # the full cold cost again once a base pool exists, and must be
    # correct cold on its own.
    timed('search q=laptop under 50000 distinct',
          lambda: master.paginated({'q': 'laptop', 'currency': 'INR',
                                    'max_price': 50000}, 1, 24))
    timed('recommend Laptops excl Dell <=45000 distinct',
          lambda: master.recommend({'category': 'Laptops',
                                    'currency': 'INR',
                                    'exclude_brands': ['Dell'],
                                    'max_price': 45000}))
    timed('chat Dell exclusion laptop under 45000 distinct',
          lambda: shopping_chat('Dell nahi chahiye, laptop dikhao under 45000'))
    timed('search q=iPhone 15 screen protector',
          lambda: master.paginated({'q': 'iPhone 15 screen protector',
                                    'currency': 'INR'}, 1, 24))
    timed('search q=iPhone 15 lens protector',
          lambda: master.paginated({'q': 'iPhone 15 lens protector',
                                    'currency': 'INR'}, 1, 24))
    timed('chat iPhone 15 screen protector',
          lambda: shopping_chat('iPhone 15 screen protector'))
    timed('chat iPhone 15 lens protector',
          lambda: shopping_chat('iPhone 15 lens protector'))

    # Sequential session: first chat cold, second distinct chat must
    # reuse the base pool/facet derivations.
    clear_all()
    t = time.perf_counter()
    shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
    print(f"{'seq chat HP cold':44s} {(time.perf_counter()-t)*1000:8.0f}ms")
    t = time.perf_counter()
    out = shopping_chat('Dell nahi chahiye, laptop dikhao under 45000')
    print(f"{'seq chat Dell distinct after HP':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms count={out.get('matching_count')} "
          f"cache={master.cache_stats()}")
    t = time.perf_counter()
    out = shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
    print(f"{'seq chat HP warm repeat':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms count={out.get('matching_count')}")

    # Startup prewarm: background cost, then first search/chat.
    clear_all()
    t = time.perf_counter()
    steps = master._warm_cache_now()
    print(f"{'prewarm _warm_cache_now':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms steps={steps} "
          f"cache={master.cache_stats()}")
    t = time.perf_counter()
    out, total = master.paginated({'q': 'laptop', 'currency': 'INR'}, 1, 24)
    print(f"{'first search q=laptop after prewarm':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms total={total}")
    t = time.perf_counter()
    out = shopping_chat('HP nahi chahiye, laptop dikhao under 60000')
    print(f"{'first chat HP after prewarm':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms count={out.get('matching_count')}")
    t = time.perf_counter()
    out = shopping_chat('Dell nahi chahiye, laptop dikhao under 45000')
    print(f"{'distinct chat Dell after prewarm+HP':44s} "
          f"{(time.perf_counter()-t)*1000:8.0f}ms count={out.get('matching_count')}")

    for label, warm_first in (('5 concurrent q=laptop cold', False),
                              ('5 concurrent q=laptop warm', True)):
        clear_all()
        if warm_first:
            master.paginated({'q': 'laptop', 'currency': 'INR'}, 1, 24)
        errors, times = [], []

        def run():
            t = time.perf_counter()
            try:
                master.paginated({'q': 'laptop', 'currency': 'INR'}, 1, 24)
            except Exception as e:  # noqa: BLE001 - profile reporting
                errors.append(repr(e))
            times.append(time.perf_counter() - t)

        threads = [threading.Thread(target=run) for _ in range(5)]
        t = time.perf_counter()
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        print(f'{label:44s} wall={(time.perf_counter()-t)*1000:8.0f}ms '
              f'max_req={max(times)*1000:.0f}ms errors={errors}')
    print(f"cache={master.cache_stats()} "
          f"rss_max_mb={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f}")
    if tmp:
        tmp.cleanup()


if __name__ == '__main__':
    main()
