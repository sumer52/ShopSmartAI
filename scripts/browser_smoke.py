"""Playwright browser checks against a disposable catalog, never production.
Run from the project root after npm ci and playwright install chromium.
Optionally set SHOPSMART_CHROMIUM to a trusted local Chromium executable.
"""
import os, subprocess, tempfile, time, urllib.request, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from backend.catalog import ingest

def fixture(n,name,category,price,specs=None):
    return dict(id=f'{n:024x}',name=name,category=category,brand=name.split()[0],price=price,currency='INR',specs=specs or {},source='https://www.kaggle.com/datasets/example/fixture',license='CC0',snapshot='2025',product_url='',rating=None)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        env={'SQLITE_FILE':tmp+'/smoke.sqlite','DATABASE_URL':'','GROQ_API_KEY':'','TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':'','NEON_AUTH_JWKS_URL':''}
        os.environ.update(env)
        ingest([fixture(1,'Apple iPhone 13','Smartphones',43900),fixture(2,'Apple iPhone 13 Pro','Smartphones',59900),fixture(3,'Linen summer dress','Fashion & Accessories',1500),fixture(4,'Blue summer dress','Fashion & Accessories',1600),fixture(5,'Phone case for iPhone 13','Smartphones',100),fixture(6,'Running shoes','Fashion & Accessories',1500)])
        api=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000'],env=os.environ.copy())
        vite=subprocess.Popen(['npm','run','dev','--','--host','127.0.0.1','--strictPort'],cwd='frontend',env=os.environ.copy())
        try:
            for _ in range(60):
                if api.poll() is not None or vite.poll() is not None:raise RuntimeError('Local server exited')
                try:
                    urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=1).close()
                    urllib.request.urlopen('http://127.0.0.1:5173/',timeout=1).close()
                    break
                except OSError:time.sleep(.25)
            else:raise RuntimeError('Servers did not start')
            with sync_playwright() as playwright:
                options={'headless':True}
                if os.getenv('SHOPSMART_CHROMIUM'):options['executable_path']=os.environ['SHOPSMART_CHROMIUM']
                browser=playwright.chromium.launch(**options)
                errors=[]
                page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto('http://127.0.0.1:5173/')
                page.get_by_text('Catalog mode',exact=True).wait_for()
                shots=Path(os.getenv('SHOPSMART_SCREENSHOTS','browser-screenshots'));shots.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(shots/'desktop-home.png'))
                page.locator('#catalog').click()
                page.locator('input[name=q]').fill('iphon 13')
                page.get_by_role('button',name='Search catalog').click()
                page.locator('.catalog-results .product h3').first.wait_for()
                assert page.locator('.catalog-results .product h3').all_inner_texts()==['Apple iPhone 13']
                page.locator('#closeModal').click()
                page.locator('#input').fill('Find a dress')
                page.locator('#send').click()
                page.locator('.budget-panel').wait_for()
                page.get_by_label('Minimum price',exact=True).fill('1500')
                page.get_by_label('Maximum price',exact=True).fill('1550')
                page.get_by_text('1 match',exact=True).wait_for()
                page.get_by_role('button',name='Apply budget',exact=True).click()
                page.locator('#messages .product h3').first.wait_for()
                assert page.locator('#messages .product h3').all_inner_texts()==['Linen summer dress']
                page.locator('#new').click()
                page.locator('#input').fill('Find a dress under ₹2000')
                page.locator('#send').click()
                page.locator('#messages .product').first.wait_for()
                assert set(page.locator('#messages .product h3').all_inner_texts())=={'Linen summer dress','Blue summer dress'}
                page.locator('#messages .product').first.get_by_role('button',name='Save',exact=True).click()
                page.locator('#saved').click()
                assert page.locator('#modal .product h3').all_inner_texts()
                page.locator('#closeModal').click()
                for index in range(2):page.locator('#messages .product').nth(index).get_by_role('button',name='Compare',exact=True).click()
                page.locator('#compare').click()
                page.locator('#messages table').last.wait_for()
                assert 'Recorded price' in page.locator('#messages table').last.inner_text()
                page.locator('#messages .product').first.get_by_role('button',name='View details').click()
                page.get_by_role('button',name='Review summary').click();page.get_by_text('Genuine review text is not present',exact=False).wait_for()
                page.locator('#closeModal').click();page.locator('#recent').click();assert page.locator('#modal .product h3').count()==1
                page.get_by_role('button',name='Clear history').click();assert page.get_by_text('Open product details to add items here.').is_visible();page.locator('#closeModal').click()
                page.locator('#new').click();page.locator('#shopMode').select_option('quick')
                page.locator('#input').fill('Find a dress');page.locator('#send').click();page.locator('#messages .product').first.wait_for()
                page.locator('.refine-panel summary').last.click();page.get_by_label('Sort',exact=True).select_option('price_desc')
                with page.expect_response(lambda r: '/api/chat' in r.url and r.request.method=='POST') as pending:page.get_by_role('button',name='Apply filters').click()
                assert pending.value.ok
                page.locator('#messages .response').last.locator('.product h3').first.wait_for()
                assert page.locator('#messages .response').last.locator('.product h3').all_inner_texts()==['Blue summer dress','Linen summer dress']
                page.screenshot(path=str(shots/'desktop-shopping.png'))
                page.locator('#imageSearch').click();page.locator('#modal input[type=file]').set_input_files({'name':'bad.png','mimeType':'image/png','buffer':b'not an image'});page.get_by_role('button',name='Check image').click()
                page.get_by_text('Invalid or unsupported image',exact=False).wait_for();page.locator('#closeModal').click()
                # Test speech text confirmation without external microphone/network.
                page.evaluate("window.SpeechRecognition=class {start(){this.onresult({results:[[{transcript:'shoes under 2000'}]]});this.onend()}}")
                page.locator('#voice').click();assert page.locator('#input').input_value()=='shoes under 2000';assert page.get_by_text('Review the recognized text, then press Send.').is_visible()
                for width,height in [(390,844),(360,740),(768,1024),(1024,768)]:
                    mobile=browser.new_page(viewport={'width':width,'height':height},is_mobile=width<720,has_touch=width<720,reduced_motion='reduce')
                    mobile.on('pageerror',lambda e:errors.append(str(e)))
                    mobile.goto('http://127.0.0.1:5173/')
                    mobile.get_by_text('Catalog mode',exact=True).wait_for()
                    assert mobile.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),width
                    if width<720:
                        mobile.locator('#openRail').click();assert mobile.locator('#rail').is_visible()
                        mobile.locator('#catalog').click();assert mobile.locator('#modal').is_visible()
                        mobile.locator('#closeModal').click()
                        mobile.locator('#contextToggle').click();assert mobile.locator('#context').is_visible()
                        mobile.locator('#closeContext').click();assert not mobile.locator('#context').is_visible()
                        mobile.locator('#input').fill('Running shoes');mobile.locator('#send').click();mobile.locator('.budget-panel').wait_for();assert mobile.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth')
                    if width==390:mobile.screenshot(path=str(shots/'mobile-shopping.png'))
                    mobile.close()
                assert not errors,errors
                browser.close()
                print('PASS: catalog typo search, live budget count, slider apply, chat, save, automatic/manual compare, mobile drawers, mode and sorting, image failure, recent history, review limitation, mocked voice confirmation, four responsive widths, no page errors')
        finally:
            for process in (vite,api):
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill()

if __name__=='__main__':main()
