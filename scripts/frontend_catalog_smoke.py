"""Verify the production frontend against a COPY of the genuine, licensed core catalog.

Usage: SHOPSMART_CHROMIUM=/path/to/chromium python -m scripts.frontend_catalog_smoke --catalog /path/to/core.sqlite
No production database, auth account, or keys are used. Optional LIGHTHOUSE_BIN runs a
local Lighthouse audit. The catalog is never copied into screenshots or Git.
"""
import argparse,json,os,shutil,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--catalog',type=Path,required=True)
    parser.add_argument('--screenshots',type=Path,default=Path('browser-screenshots'))
    args=parser.parse_args();args.screenshots.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'catalog.sqlite';shutil.copyfile(args.catalog,db)
        env=dict(os.environ,SQLITE_FILE=str(db),DATABASE_URL='',GROQ_API_KEY='',TAVILY_API_KEY='',NEON_AUTH_BASE_URL='',NEON_AUTH_JWKS_URL='')
        api=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000'],env=env)
        web=subprocess.Popen(['npm','run','preview','--','--host','127.0.0.1','--port','5173','--strictPort'],cwd='frontend',env=env)
        try:
            for _ in range(120):
                try:
                    if api.poll() is not None or web.poll() is not None:raise RuntimeError('Startup failed')
                    with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=1) as r:health=json.load(r)
                    urllib.request.urlopen('http://127.0.0.1:5173/',timeout=1).close()
                    break
                except OSError:time.sleep(.5)
            else:raise RuntimeError('Startup timed out')
            with sync_playwright() as playwright:
                options={'headless':True,'args':['--no-sandbox']}
                if os.getenv('SHOPSMART_CHROMIUM'):options['executable_path']=os.environ['SHOPSMART_CHROMIUM']
                browser=playwright.chromium.launch(**options)
                page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
                errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
                page.goto('http://127.0.0.1:5173/')
                page.get_by_text('Catalog mode',exact=True).wait_for()
                expect(page.locator('#featured')).to_be_visible(timeout=20000)
                photos=page.locator('#featured img');rows=page.locator('.featured-product')
                assert 1<=rows.count()<=3
                cards=[]
                for row in rows.all():
                    img=row.locator('img');img.scroll_into_view_if_needed();img.evaluate('(img)=>img.decode()')
                    product_id=row.get_attribute('data-product-id')
                    with urllib.request.urlopen('http://127.0.0.1:8000/api/products/'+product_id) as r:record=json.load(r)
                    assert row.locator('h3').inner_text()==record['name']
                    assert record['image_evidence'] and img.evaluate('(i)=>i.naturalWidth>0')
                    cards.append({'id':product_id,'title':record['name'],'price':record['price'],'currency':record['currency'],'image_evidence_count':len(record['image_evidence'])})
                page.locator('#featured').scroll_into_view_if_needed()
                page.screenshot(path=str(args.screenshots/'real-catalog-home.png'))
                rows.first.get_by_role('button',name='View details:',exact=False).click()
                expect(page.locator('#modal')).to_be_visible()
                expect(page.locator('#modal .image-carousel img').first).to_be_visible()
                page.locator('#modal .image-carousel img').first.evaluate('(img)=>img.decode()')
                page.screenshot(path=str(args.screenshots/'real-catalog-details.png'))
                page.locator('#closeModal').click()
                page.locator('#catalog').click();page.locator('input[name=q]').fill('iPhone 13');page.get_by_role('button',name='Search catalog').click()
                expect(page.locator('.catalog-results .product').first).to_be_visible(timeout=20000)
                count=page.locator('.catalog-results .product').count()
                assert not errors,errors
                browser.close()
            report={'catalog_count':health['catalog_count'],'database':health['database'],'featured':cards,'search_card_count':count,'page_errors':errors,'note':'Local genuine catalog copy; not production or review-rights verification.'}
            if os.getenv('LIGHTHOUSE_BIN'):
                path=args.screenshots/'lighthouse-real-catalog.json'
                command=[os.environ['LIGHTHOUSE_BIN'],'http://127.0.0.1:5173/','--output=json','--output-path='+str(path),'--only-categories=performance,accessibility','--chrome-flags=--headless --no-sandbox --disable-dev-shm-usage','--quiet']
                result=subprocess.run(command,env=dict(env,CHROME_PATH=os.environ.get('SHOPSMART_CHROMIUM','')),timeout=150)
                if result.returncode==0 and path.exists():
                    data=json.loads(path.read_text());report['lighthouse']={k:round(v['score']*100) if v['score'] is not None else None for k,v in data['categories'].items()}
                    report['lighthouse']['LCP_ms']=data['audits']['largest-contentful-paint']['numericValue'];report['lighthouse']['CLS']=data['audits']['cumulative-layout-shift']['numericValue'];report['lighthouse']['TBT_ms']=data['audits']['total-blocking-time']['numericValue']
                else:report['lighthouse']={'status':'failed','exit':result.returncode}
            (args.screenshots/'real-catalog-report.json').write_text(json.dumps(report,indent=2))
            print(json.dumps(report,indent=2))
        finally:
            for p in (api,web):
                p.terminate()
                try:p.wait(timeout=10)
                except subprocess.TimeoutExpired:p.kill()

if __name__=='__main__':main()
