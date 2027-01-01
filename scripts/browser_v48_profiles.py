"""Capability-controlled profile and browser compatibility checks on a local fixture."""
import argparse,json,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from functools import partial
from playwright.sync_api import sync_playwright,expect
from scripts.v48_lighthouse_fixture import Handler
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 srv=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory='frontend/dist'));threading.Thread(target=srv.serve_forever,daemon=True).start()
 url=f'http://127.0.0.1:{srv.server_port}';results=[]
 with sync_playwright() as pw:
  for name in ('chromium','firefox','webkit'):
   browser=getattr(pw,name).launch(headless=True)
   for case in ('desktop','reduced','touch') if name=='chromium' else ('desktop','reduced'):
    mobile=case=='touch';context=browser.new_context(viewport={'width':390,'height':844} if mobile else {'width':1440,'height':900},has_touch=mobile,reduced_motion='reduce' if case=='reduced' else 'no-preference')
    # This is a synthetic high-capability environment; not real hardware FPS.
    context.add_init_script("""Object.defineProperty(navigator,'hardwareConcurrency',{get:()=>8});Object.defineProperty(navigator,'deviceMemory',{get:()=>8});if(navigator.connection){try{Object.defineProperty(navigator.connection,'saveData',{get:()=>false})}catch{}}""")
    page=context.new_page();errs=[];page.on('pageerror',lambda e:errs.append(str(e)))
    page.goto(url);expect(page.get_by_text('Catalog mode',exact=True)).to_be_visible()
    hover=page.evaluate("matchMedia('(hover: hover) and (pointer: fine)').matches")
    profile='reduced' if case=='reduced' else 'high' if hover else 'balanced'
    expect(page.locator('html')).to_have_attribute('data-motion-profile',profile)
    if page.locator('#openRail').is_visible():page.locator('#openRail').click()
    select=page.locator('#motionProfile');select.select_option('balanced');expect(page.locator('html')).to_have_attribute('data-motion-profile','reduced' if case=='reduced' else 'balanced')
    select.select_option('reduced');expect(page.locator('html')).to_have_attribute('data-motion-profile','reduced')
    select.select_option('high');expect(page.locator('html')).to_have_attribute('data-motion-profile',profile)
    assert not errs,errs
    results.append({'browser':name,'case':case,'auto_profile':profile,'fine_hover':hover,'switching_passed':True,'no_js_errors':True})
    context.close()
   browser.close()
 srv.shutdown();a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(results,indent=2));print('PASS',len(results),'capability-controlled profile checks')
if __name__=='__main__':main()
