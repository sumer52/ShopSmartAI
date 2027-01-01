"""Playwright browser checks against a disposable catalog, never production.
Run from the project root after npm ci and playwright install chromium.
Optionally set SHOPSMART_CHROMIUM to a trusted local Chromium executable.
"""
import os, subprocess, tempfile, time, urllib.request, sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from backend.catalog import ingest
from backend import master,v3,evidence
from PIL import Image

def fixture(n,name,category,price,specs=None):
    return dict(id=f'{n:024x}',name=name,category=category,brand=name.split()[0],price=price,currency='INR',specs=specs or {},source='https://www.kaggle.com/datasets/example/fixture',license='CC0',snapshot='2025',product_url='',rating=None)

def attach_metrics(page):
    page.add_init_script("""(() => {
      window.shopMetrics={lcp_ms:null,cls:0,event_duration_max_ms:null};
      for(const [type, callback] of [
        ['largest-contentful-paint', entries=>{for(const e of entries)window.shopMetrics.lcp_ms=e.startTime}],
        ['layout-shift',entries=>{for(const e of entries)if(!e.hadRecentInput)window.shopMetrics.cls+=e.value}],
        ['event',entries=>{for(const e of entries)if(e.interactionId)window.shopMetrics.event_duration_max_ms=Math.max(window.shopMetrics.event_duration_max_ms||0,e.duration)}]
      ])try{new PerformanceObserver(list=>callback(list.getEntries())).observe({type,buffered:true,durationThreshold:16})}catch{}
    })()""")

def audit_accessibility(page, label, report):
    page.add_script_tag(path='frontend/node_modules/axe-core/axe.min.js')
    result=page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {passes:r.passes.length,violations:r.violations.map(v=>({id:v.id,impact:v.impact,description:v.description,targets:v.nodes.map(n=>n.target)}))}}""")
    report[label]=result

def audit_layout(page, width):
    # Inspect scrolling containers, composer and header rather than only the clipped root.
    assert page.evaluate("""() => ['#shopping','#content','#composer','header'].every(s=>{const e=document.querySelector(s);return e.scrollWidth<=e.clientWidth+2})"""), width
    assert page.evaluate("""() => {const e=document.getElementById('send').getBoundingClientRect();return e.left>=0&&e.right<=innerWidth+1&&e.bottom<=innerHeight+1}"""),width
    assert page.evaluate("getComputedStyle(document.querySelector('.ambient')).pointerEvents==='none'")

def main():
    with tempfile.TemporaryDirectory() as tmp:
        env={'SQLITE_FILE':tmp+'/smoke.sqlite','DATABASE_URL':'','GROQ_API_KEY':'','TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':'','NEON_AUTH_JWKS_URL':''}
        os.environ.update(env)
        ingest([fixture(1,'Apple iPhone 13','Smartphones',43900),fixture(2,'Apple iPhone 13 Pro','Smartphones',59900),fixture(3,'Linen summer dress','Fashion & Accessories',1500),fixture(4,'Blue summer dress','Fashion & Accessories',1600),fixture(5,'Phone case for iPhone 13','Smartphones',100),fixture(6,'Running shoes','Fashion & Accessories',1500),fixture(7,'Nike Black Running Shoes Size UK 9','Fashion & Accessories',1300,{'colour':'Black','size':'9','material':'Mesh'}),fixture(8,'Puma Blue Running Shoes Size UK 8','Fashion & Accessories',1100,{'colour':'Blue','size':'8','material':'Leather'})])
        # Synthetic, disposable fixtures exercise the real index/browser path, not catalog provenance.
        laptops=[fixture(9,'Acer lightweight travel laptop','Laptops',35000),fixture(10,'HP lightweight travel laptop','Laptops',55000),fixture(11,'Dell gaming laptop','Laptops',80000)]
        for p in laptops:p['source']='https://www.kaggle.com/datasets/vibishjoe/2026-laptop-prices-and-specifications-in16k-items'
        ingest(laptops)
        master.migrate();v3.ensure_schema()
        from scripts.build_semantic_index import build
        index=Path(tmp)/'catalog-index.npz';build(index,2);os.environ['SHOPSMART_SEMANTIC_INDEX']=str(index)

        src={'product_id':f'{7:024x}','source_url':'https://example.test/browser-fixture','license':'CC0 (test fixture only)','author':'Test'}
        Image.new('RGB',(24,24),'red').save(tmp+'/test.png');Image.new('RGB',(24,24),'orange').save(tmp+'/test2.png')
        evidence.import_manifest(evidence.Manifest.model_validate({'images':[{**src,'file':'test.png'},{**src,'file':'test2.png'}],'reviews':[{**src,'review_text':'Test fixture: comfortable fit.'}],'size_charts':[{**src,'unit':'cm','measurement_type':'foot','size_system':'UK','rows':[{'size':'9','ranges':{'foot_length':[26,27]}}]}]}),tmp)
        api=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000'],env=os.environ.copy())
        vite=subprocess.Popen(['npm','run','preview','--','--host','127.0.0.1','--port','5173','--strictPort'],cwd='frontend',env=os.environ.copy())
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
                options={'headless':True,'args':['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']}
                if os.getenv('SHOPSMART_CHROMIUM'):options['executable_path']=os.environ['SHOPSMART_CHROMIUM']
                browser=playwright.chromium.launch(**options)
                errors=[]; console_errors=[]; quality={}; metrics={}
                page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda m:console_errors.append(m.text) if m.type=='error' else None)
                attach_metrics(page)
                page.goto('http://127.0.0.1:5173/')
                page.get_by_text('Catalog mode',exact=True).wait_for()
                shots=Path(os.getenv('SHOPSMART_SCREENSHOTS','browser-screenshots'));shots.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(shots/'desktop-home.png'))
                audit_layout(page,1440)
                audit_accessibility(page,'desktop_home',quality)
                # Desktop navigation is keyboard reachable and returns to the same workspace.
                page.locator('#toggleRailDesktop').click()
                expect(page.locator('#toggleRailDesktop')).to_have_attribute('aria-expanded','false')
                expect(page.locator('#rail')).not_to_be_visible()
                page.locator('#toggleRailDesktop').click()
                expect(page.locator('#toggleRailDesktop')).to_have_attribute('aria-expanded','true')
                expect(page.locator('#rail')).to_be_visible()
                assert page.evaluate("getComputedStyle(document.querySelector('.ambient-light')).animationName==='none'")
                metrics['1440x900_home']=page.evaluate('window.shopMetrics')
                page.locator('#catalog').click()
                page.locator('input[name=q]').fill('iphon 13')
                page.get_by_role('button',name='Search catalog').click()
                page.locator('.catalog-results .product h3').first.wait_for()
                assert page.locator('.catalog-results .product h3').all_inner_texts()==['Apple iPhone 13']
                page.get_by_label('Search method').select_option('semantic')
                page.get_by_label('Category',exact=True).select_option('Laptops')
                page.get_by_label('Maximum price (₹)').fill('40000')
                page.locator('input[name=q]').fill('lightweight travel laptop')
                page.get_by_role('button',name='Search catalog').click()
                expect(page.locator('.catalog-results .product h3')).to_have_count(1)
                expect(page.locator('.catalog-results .product h3')).to_have_text('Acer lightweight travel laptop')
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
                expect(page.locator('#messages .product h3')).to_have_count(2)
                actual_names=page.locator('#messages .product h3').all_inner_texts()
                assert set(actual_names)=={'Linen summer dress','Blue summer dress'},actual_names
                page.locator('#messages .product').first.get_by_role('button',name='Save',exact=True).click();expect(page.locator('#toast')).to_have_text('Saved to your shortlist')
                page.locator('#saved').click()
                assert page.locator('#modal .product h3').all_inner_texts()
                page.locator('#closeModal').click()
                for index in range(2):page.locator('#messages .product').nth(index).get_by_role('button',name='Compare',exact=True).click()
                page.locator('#compare').click()
                page.locator('#messages table').last.wait_for();audit_accessibility(page,'comparison',quality)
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
                expect(page.locator('#messages .response')).to_have_count(2)
                expect(page.locator('#messages .response').last.locator('.product h3')).to_have_text(['Blue summer dress','Linen summer dress'])
                page.screenshot(path=str(shots/'desktop-shopping.png'))
                page.locator('#imageSearch').click();audit_accessibility(page,'image_upload',quality);page.locator('#modal input[type=file]').set_input_files({'name':'bad.png','mimeType':'image/png','buffer':b'not an image'});page.get_by_role('button',name='Check image').click()
                page.get_by_text('Invalid or unsupported image',exact=False).wait_for();page.locator('#closeModal').click()
                # Actual controls exercised against disposable catalog and imported test evidence.
                page.locator('#new').click();page.locator('#input').fill('Running shoes under ₹2000');page.locator('#send').click()
                page.locator('#messages .product h3').first.wait_for()
                page.locator('.refine-panel summary').last.click()
                with page.expect_response(lambda r:'/api/chat' in r.url and r.request.method=='POST') as pending:
                    page.locator('.refine-panel').last.get_by_role('button',name='Black (1)',exact=True).click()
                assert pending.value.ok
                expect(page.locator('#messages .response').last.locator('.product h3')).to_have_text(['Nike Black Running Shoes Size UK 9'])
                page.locator('.refine-panel summary').last.click()
                page.locator('.refine-panel').last.get_by_role('button',name='9 (1)',exact=True).click()
                page.locator('.refine-panel').last.get_by_role('button',name='Mesh (1)',exact=True).click()
                with page.expect_response(lambda r:'/api/chat' in r.url and r.request.method=='POST') as pending:
                    page.get_by_role('button',name='Apply filters').click()
                assert pending.value.ok
                expect(page.locator('#messages .response').last.locator('.product h3')).to_have_text(['Nike Black Running Shoes Size UK 9'])
                page.locator('#messages .response').last.get_by_role('button',name='View details').click()
                page.locator('#modal .image-carousel img').first.wait_for()
                expect(page.locator('#modal .image-carousel img')).to_have_count(2)
                page.locator('#modal .image-carousel img').first.evaluate('(img)=>img.decode()')
                page.locator('#modal').get_by_role('button',name='Next',exact=True).click();page.locator('#modal').get_by_text('2 / 2',exact=True).wait_for()
                page.locator('#modal').get_by_role('button',name='Previous',exact=True).click()
                page.locator('#modal').get_by_role('button',name='Expand product image 1').click()
                page.get_by_role('button',name='Zoom in',exact=True).click()
                expect(page.locator('.zoom-viewport')).to_have_class('zoom-viewport zoomed')
                page.get_by_role('button',name='Zoom out',exact=True).click()
                page.get_by_role('button',name='Back to details',exact=True).click()
                page.locator('#modal .image-carousel img').first.wait_for()
                audit_accessibility(page,'product_details',quality)
                page.screenshot(path=str(shots/'desktop-product-detail.png'))
                page.get_by_role('button',name='Review summary').click()
                page.get_by_text('1 imported reviews analyzed',exact=False).wait_for()
                page.get_by_role('button',name='Size assistance').click()
                page.get_by_label('foot length (cm)').fill('26.5')
                page.get_by_role('button',name='Match chart sizes').click()
                page.get_by_text('Chart-matching sizes: 9.',exact=False).wait_for()
                page.locator('#closeModal').click()
                page.locator('#imageSearch').click()
                page.locator('#modal input[type=file]').set_input_files(tmp+'/test.png')
                page.get_by_role('button',name='Check image').click()
                expect(page.locator('#modal .product h3')).to_have_text(['Nike Black Running Shoes Size UK 9'])
                page.locator('#closeModal').click()
                # Quick reply executes a real backend request (not a decorative button).
                with page.expect_response(lambda r:'/api/chat' in r.url and r.request.method=='POST') as pending:
                    page.locator('#messages .response').last.get_by_role('button',name='Show cheaper alternatives',exact=True).click()
                assert pending.value.ok
                expect(page.locator('#messages .response').last.locator('.reply-text')).not_to_be_empty()
                # Settings persist on reload and can be cleared; shortlist can be reopened and cleared.
                page.locator('#pref').click()
                page.locator('#modal input[name=budget]').fill('1800')
                page.locator('#modal input[name=brand]').fill('Nike')
                page.get_by_role('button',name='Save preferences').click()
                page.reload();page.get_by_text('Catalog mode',exact=True).wait_for()
                page.locator('#pref').click();expect(page.locator('#modal input[name=budget]')).to_have_value('1800')
                page.get_by_role('button',name='Clear preferences').click()
                page.locator('#saved').click();page.get_by_role('button',name='Clear shortlist').click()
                page.get_by_text('Save recommended products to revisit them here.').wait_for();page.locator('#closeModal').click()
                # Voice adapter, three languages, no auto-submit, and denial; no external microphone/network.
                page.evaluate("""() => {window.SpeechRecognition=class {start(){window.lastSpeechLang=this.lang;this.onresult({results:[[{transcript:'shoes under 2000'}]]});this.onend()}};}""")
                for lang,locale in [('en','en-IN'),('hi','hi-IN'),('te','te-IN')]:
                    page.locator('#lang').select_option(lang);page.locator('#voice').click()
                    assert page.evaluate('window.lastSpeechLang')==locale
                    assert page.locator('#input').input_value()=='shoes under 2000'
                    assert page.get_by_text('Review the recognized text, then press Send.').is_visible()
                page.evaluate("() => {window.SpeechRecognition=class {start(){this.onerror({error:'not-allowed'});this.onend()}};}")
                page.locator('#voice').click();page.get_by_text('Voice recognition failed or permission was denied.',exact=False).wait_for()
                # Actual Chromium recording from its synthetic test microphone; no real speech or external provider.
                page.locator('#voice').click();page.get_by_role('heading',name='Voice query').wait_for();audit_accessibility(page,'voice_dialog',quality)
                page.get_by_role('button',name='Record audio').click()
                page.get_by_text('Recording… Stop when finished',exact=False).wait_for()
                page.wait_for_timeout(700)  # Deliberately collect several real MediaRecorder data chunks.
                page.get_by_role('button',name='Stop recording').click()
                page.get_by_text('Recording ready.',exact=False).wait_for()
                page.get_by_role('button',name='Transcribe audio').click()
                page.get_by_text('Server transcription is unavailable.',exact=False).wait_for()
                assert page.locator('#input').input_value()=='shoes under 2000'
                page.locator('#closeModal').click()

                # Exercise the new streamed chat controls against the real disposable backend.
                page.locator('#lang').select_option('en');page.locator('#new').click()
                page.locator('#input').fill('Find a dress under 2000');page.locator('#send').click()
                expect(page.locator('#messages .product')).to_have_count(2)
                page.locator('#messages .response').last.get_by_role('button',name='Regenerate',exact=True).click()
                expect(page.locator('#messages .product')).to_have_count(2)
                page.locator('#messages .message.user').last.get_by_role('button',name='Edit',exact=True).click()
                expect(page.locator('#modal')).to_be_visible()
                expect(page.locator('#modal #modalHeading')).to_have_text('Edit message')
                page.locator('#modal textarea').fill('Find a dress under 1550')
                page.get_by_role('button',name='Send edited message').click()
                expect(page.locator('#messages .product h3')).to_have_text(['Linen summer dress'])
                page.get_by_role('button',name='Manage chat Find a dress under 1550').click()
                page.get_by_label('Chat name').fill('Edited dress shopping');page.get_by_role('button',name='Rename chat').click()
                expect(page.get_by_role('button',name='Edited dress shopping',exact=True)).to_be_visible()
                page.get_by_role('button',name='Manage chat Edited dress shopping').click()
                page.once('dialog',lambda dialog:dialog.accept())
                page.get_by_role('button',name='Delete chat',exact=True).click()
                expect(page.get_by_role('button',name='Edited dress shopping',exact=True)).to_have_count(0)
                page.locator('#input').fill('Find running shoes under 2000')
                page.evaluate("() => {document.getElementById('send').click();document.getElementById('stop').click()}")
                page.get_by_text('Response stopped.',exact=True).wait_for()
                page.locator('#new').click()
                with page.expect_response(lambda r:'/api/chat/stream' in r.url and r.request.method=='POST') as pending:
                    page.locator('#gift').click()
                assert pending.value.ok
                expect(page.locator('#messages .response').last.locator('.reply-text')).not_to_be_empty()
                page.locator('#bundle').click()
                page.get_by_label('Clothing',exact=True).check()
                page.get_by_label('Footwear',exact=True).check()
                page.get_by_label('Combined maximum budget (₹)',exact=True).fill('6000')
                with page.expect_response(lambda r:'/api/v3/bundles' in r.url and r.request.method=='POST') as pending:
                    page.get_by_role('button',name='Find bundles').click()
                assert pending.value.ok
                expect(page.locator('#modal .bundle-option').first).to_be_visible()
                page.locator('#closeModal').click()
                page.locator('#about').click();expect(page.locator('#modal .dataset-item').first).to_be_visible()
                page.locator('#closeModal').click()
                page.locator('#account').click();expect(page.locator('#modalHeading')).to_have_text('Account unavailable')
                page.locator('#closeModal').click()
                # Each simulated user reaches the same local proxy IP. The desktop
                # suite can consume the guest 20/minute limit; restart *only* the
                # disposable API with the same test DB before independent viewport
                # cases. No production limiter is changed or disabled.
                api.terminate();api.wait(timeout=10)
                api=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000'],env=os.environ.copy())
                for _ in range(60):
                    try:urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=1).close();break
                    except OSError:time.sleep(.25)
                else:raise RuntimeError('Disposable viewport API restart failed')
                for width,height in [(390,844),(360,800),(768,1024),(1024,768),(1366,768),(1920,1080)]:
                    mobile=browser.new_page(viewport={'width':width,'height':height},is_mobile=width<720,has_touch=width<720,reduced_motion='reduce')
                    mobile.on('pageerror',lambda e:errors.append(str(e)))
                    mobile.on('console',lambda m:console_errors.append(m.text) if m.type=='error' else None)
                    attach_metrics(mobile)
                    mobile.goto('http://127.0.0.1:5173/')
                    mobile.get_by_text('Catalog mode',exact=True).wait_for()
                    assert mobile.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),width
                    audit_layout(mobile,width)
                    mobile.screenshot(path=str(shots/f'home-{width}x{height}.png'))
                    if width in (360,390,768,1024,1920):audit_accessibility(mobile,f'home_{width}',quality)
                    metrics[f'{width}x{height}_home']=mobile.evaluate('window.shopMetrics')
                    if width<720:
                        mobile.locator('#openRail').click();assert mobile.locator('#rail').is_visible()
                        mobile.locator('#catalog').click();assert mobile.locator('#modal').is_visible()
                        mobile.locator('#closeModal').click()
                        mobile.locator('#contextToggle').click();assert mobile.locator('#context').is_visible()
                        mobile.locator('#closeContext').click();assert not mobile.locator('#context').is_visible()
                        mobile.locator('#input').fill('Running shoes');mobile.locator('#send').click()
                        try:mobile.locator('.budget-panel').wait_for(timeout=15000)
                        except Exception as exc:raise AssertionError(f'Viewport {width}, actual response: '+mobile.locator('#messages').inner_text()) from exc
                        assert mobile.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth')
                    mobile.screenshot(path=str(shots/f'viewport-{width}x{height}.png'))
                    mobile.close()
                normal=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='no-preference')
                normal.on('pageerror',lambda e:errors.append(str(e)))
                normal.on('console',lambda m:console_errors.append(m.text) if m.type=='error' else None)
                normal.goto('http://127.0.0.1:5173/')
                normal.get_by_text('Catalog mode',exact=True).wait_for()
                if not normal.locator('#motionToggle').is_disabled():
                    assert normal.evaluate("getComputedStyle(document.querySelector('.ambient-light')).animationName!=='none'")
                    normal.locator('#motionToggle').click()
                    assert normal.evaluate("getComputedStyle(document.querySelector('.ambient-light')).animationName==='none'")
                    normal.reload();expect(normal.locator('#motionToggle')).to_have_attribute('aria-pressed','true')
                    normal.locator('#motionToggle').click()
                normal.close()
                (shots/'frontend-quality.json').write_text(json.dumps({'environment':'Chromium, disposable local catalog, Vite production build; unthrottled lab data, not field INP or Lighthouse','accessibility':quality,'performance':metrics,'uncaught_page_errors':errors,'browser_console_errors':console_errors},indent=2))
                assert not errors,errors
                assert not any(v['impact'] in ('critical','serious') for run in quality.values() for v in run['violations']),quality
                assert all(v is not None for v in metrics.values()),metrics
                browser.close()
                print('PASS: regenerate, edit, rename, delete, stop, catalog typo search, live budget count, slider apply, chat, save, automatic/manual compare, mobile drawers, mode and sorting, image failure, recent history, review limitation, colour, size, material filters, imported image/review/size evidence, quick reply, gift, bundle, source audit, account-unconfigured state, preferences, shortlist clear, mocked voice for three locales + denial, six responsive viewports plus 1440 desktop, zoom, sidebar collapse, reduced-motion and background preference, no page errors')
        finally:
            for process in (vite,api):
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill()

if __name__=='__main__':main()
