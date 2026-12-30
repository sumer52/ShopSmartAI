"""V4 responsive and purchase-flow browser gate on disposable fixtures."""
import json,os,re,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from backend.catalog import ingest
from backend import master,v3

def main():
    output=Path(os.getenv('SHOPSMART_SCREENSHOTS','artifacts/v4'));output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(SQLITE_FILE=tmp+'/v4.sqlite',DATABASE_URL='',GROQ_API_KEY='',TAVILY_API_KEY='',NEON_AUTH_BASE_URL='',NEON_AUTH_JWKS_URL='')
        rows=[]
        for i in range(1,6):
            rows.append(dict(id=f'{i:024x}',name=f'Samsung Galaxy A{10+i} 5G Smartphone',category='Smartphones',brand='Samsung',price=10000+i*1000,currency='INR',specs={'ram_gb':str(4+i),'network':'5G','battery_mah':str(4000+i*100)},source='https://www.kaggle.com/datasets/example/v4-browser-fixture',license='CC0',snapshot='2025',product_url=f'https://www.flipkart.com/test/p/itmabc{i}',rating=None))
        ingest(rows);master.migrate();v3.ensure_schema()
        with master.transaction() as c:
            for statement in Path('backend/migrations/v45_historical_archive.sql').read_text().split(';'):
                if statement.strip():c.execute(statement)
            master.q(c,'INSERT INTO retailer_archive_sources_v45 VALUES (?,?,?,?,?,?)',('fixture','https://www.kaggle.com/datasets/example/fixture','CC0','2024-01-01','hash','test fixture'))
            master.q(c,'INSERT INTO retailer_archive_variants_v45 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',('fixture','one','Smartphones',None,'Samsung Archive Fixture','Samsung','Fixture','Black','8 GB','128 GB',15000,None,'INR',None))

        api=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8011'],env=os.environ.copy(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        report=[]
        try:
            for _ in range(80):
                try:urllib.request.urlopen('http://127.0.0.1:8011/health',timeout=1).close();break
                except OSError:time.sleep(.25)
            else:raise RuntimeError('Local API not ready')
            with sync_playwright() as pw:
                engine=os.getenv('SHOPSMART_BROWSER','chromium')
                if engine not in ('chromium','firefox','webkit'):raise ValueError('Unsupported browser')
                options={'headless':True}
                if engine=='chromium':
                    options['args']=['--no-sandbox']
                    if os.getenv('SHOPSMART_CHROMIUM'):options['executable_path']=os.environ['SHOPSMART_CHROMIUM']
                browser=getattr(pw,engine).launch(**options)
                viewports=[(320,700),(360,800),(390,844),(430,932),(768,1024),(1024,768),(1280,800),(1440,900),(1920,1080)] if engine=='chromium' else [(390,844),(1440,900)]
                for width,height in viewports:
                    context_options=dict(viewport={'width':width,'height':height},has_touch=width<768,reduced_motion='reduce')
                    if engine!='firefox':context_options['is_mobile']=width<768
                    page=browser.new_page(**context_options)
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto('http://127.0.0.1:8011/app');page.get_by_text('Catalog mode',exact=True).wait_for()
                    if width in (390,1440):
                        page.locator('#browseWelcome').click()
                        page.get_by_label('Search method').select_option('archive')
                        page.get_by_label('Category',exact=True).select_option('Smartphones')
                        page.get_by_label('Product name',exact=True).fill('Archive Fixture')
                        page.get_by_role('button',name='Search catalog').click()
                        expect(page.get_by_role('heading',name='Samsung Archive Fixture')).to_be_visible()
                        expect(page.get_by_text(re.compile(r'₹15,000(?:\.00)? • historical dataset price'))).to_be_visible()
                        expect(page.get_by_role('button',name='Compare selected products')).to_be_hidden()
                        assert page.locator('.catalog-results a').count()==1
                        page.screenshot(path=str(output/f'archive-{width}.png'))
                        page.locator('#closeModal').click()
                    page.locator('#input').fill('Samsung 5G phones under ₹25,000');page.locator('#send').click()
                    table=page.locator('.comparison table').last;table.wait_for(timeout=20000)
                    expected=2 if width<=768 else 4
                    assert table.locator('thead th').count()==expected+1,(width,table.locator('thead th').count())
                    assert page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),width
                    assert page.evaluate("""() => ['#shopping','#content','#composer','header'].every(s=>{const e=document.querySelector(s);return e.scrollWidth<=e.clientWidth+2})"""),width
                    section=page.locator('.comparison-section').last;section.scroll_into_view_if_needed()
                    if width<=768:
                        assert table.evaluate('(t)=>t.scrollWidth<=t.parentElement.clientWidth+2'),(width,'two columns must fit without horizontal scrolling')
                    page.screenshot(path=str(output/f'comparison-{width}.png'))
                    section.get_by_role('button',name='Highlight differences').click();expect(section.get_by_role('button',name='Highlight differences')).to_have_attribute('aria-pressed','false')
                    section.get_by_role('button',name='Add product').click();assert table.locator('thead th').count()==expected+2
                    section.get_by_role('button',name='Remove',exact=False).first.click();assert table.locator('thead th').count()==expected+1
                    if width==390:
                        section.get_by_role('button',name='View insights').first.click();expect(section.get_by_text('0 permitted individual reviews analyzed.')).to_be_visible()
                        section.get_by_role('button',name='Select to buy').first.click()
                        panel=page.locator('.purchase-panel').last;expect(panel.get_by_role('button',name='Confirm selection')).to_be_visible()
                        assert panel.locator('a').count()==0
                        panel.get_by_role('button',name='Confirm selection').click()
                        panel=page.locator('.purchase-panel').last;expect(panel.get_by_role('link',name='View on Flipkart')).to_be_visible()
                        page.screenshot(path=str(output/'purchase-confirmed-390.png'))
                    if width==1440:
                        page.add_script_tag(path='frontend/node_modules/axe-core/axe.min.js')
                        a=page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return r.violations.map(v=>({id:v.id,impact:v.impact}))}""")
                        assert not any(v['impact'] in ('serious','critical') for v in a),a
                    assert not errors,errors
                    report.append({'browser':engine,'width':width,'height':height,'default_product_columns':expected,'no_page_overflow':True,'toggle_add_remove':True,'page_errors':errors})
                    page.close()
                browser.close()
        finally:api.terminate();api.wait(timeout=10)
    (output/'browser-report.json').write_text(json.dumps({'scope':'local production frontend, synthetic disposable inventory; no live retailer transaction','viewports':report},indent=2))
    print('PASS',len(report),'responsive viewport workflows, purchase confirmation and missing review evidence')
if __name__=='__main__':main()
