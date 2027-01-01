"""Repeatable lab-only shell performance, motion and accessibility checks.
HTTP catalog fixture, no auth/live-network performance claim. No Lighthouse substitute.
"""
import argparse,json,os,threading,time,statistics
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
def main():
 p=argparse.ArgumentParser();p.add_argument('--label',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--assert-profile',action='store_true');p.add_argument('--dist-dir',default='frontend/dist');a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=a.dist_dir));threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}'
 results=[]
 with sync_playwright() as pw:
  args={'headless':True,'args':['--no-sandbox']}
  if os.getenv('SHOPSMART_CHROMIUM'):args['executable_path']=os.environ['SHOPSMART_CHROMIUM']
  browser=pw.chromium.launch(**args)
  for name,w,h,touch,cpu in [('desktop',1440,900,False,1),('mobile-throttled',390,844,True,4),('mobile-landscape',844,390,True,4)]:
   samples=[]
   for i in range(3):
    ctx=browser.new_context(viewport={'width':w,'height':h},has_touch=touch,is_mobile=touch,device_scale_factor=1)
    page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    def route(r):
     path=r.request.url.split('?')[0]
     data={'catalog_count':45650,'database':'Fixture','groq_configured':False} if path.endswith('/health') else [{'name':'Smartphones','count':1408},{'name':'Laptops','count':17031}] if path.endswith('/categories') else {'items':[]}
     r.fulfill(json=data)
    page.route('**/health',route);page.route('**/api/**',route)
    page.add_init_script("""window.lab={lcp:0,cls:0,longTasks:[]};for(const [type,cb] of [['largest-contentful-paint',e=>{window.lab.lcp=e.startTime}],['layout-shift',e=>{if(!e.hadRecentInput)window.lab.cls+=e.value}],['longtask',e=>window.lab.longTasks.push(e.duration)]]){try{new PerformanceObserver(l=>l.getEntries().forEach(cb)).observe({type,buffered:true})}catch{}}""")
    cdp=ctx.new_cdp_session(page);cdp.send('Emulation.setCPUThrottlingRate',{'rate':cpu})
    if touch:cdp.send('Network.enable');cdp.send('Network.emulateNetworkConditions',{'offline':False,'latency':150,'downloadThroughput':200000,'uploadThroughput':93750})
    page.goto(url,wait_until='networkidle');page.get_by_text('Catalog mode',exact=True).wait_for(timeout=15000)
    page.wait_for_timeout(500);lab=page.evaluate("""()=>({...window.lab,paint:performance.getEntriesByName('first-contentful-paint')[0]?.startTime??null,resources:performance.getEntriesByType('resource').reduce((n,e)=>n+e.transferSize,0),profile:document.documentElement.dataset.motionProfile||'legacy',overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth+1})""");lab['blocking_proxy_ms']=sum(max(0,t-50) for t in lab.pop('longTasks'));lab['page_errors']=errors
    if i==0:
     page.screenshot(path=str(a.output/f'{a.label}-{name}.png'))
     page.add_script_tag(path='frontend/node_modules/axe-core/axe.min.js');lab['axe']=page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return r.violations.map(v=>({id:v.id,impact:v.impact}))}""")
     if a.assert_profile:
      assert lab['profile'] in (['balanced','reduced'] if touch else ['high','balanced','reduced']),lab
      assert not any(v['impact'] in ('critical','serious') for v in lab['axe']),lab
      if page.locator('#openRail').is_visible():page.locator('#openRail').click()
      select=page.locator('#motionProfile');select.select_option('reduced');assert page.locator('html').get_attribute('data-motion-profile')=='reduced'
      page.emulate_media(reduced_motion='reduce');select.select_option('high');assert page.locator('html').get_attribute('data-motion-profile')=='reduced'
    assert not lab['overflow'] and not errors,lab
    samples.append(lab);ctx.close()
   results.append({'device':name,'viewport':[w,h],'cpu_throttle':cpu,'network':'150 ms / 1.6 Mbps' if touch else 'local','samples':samples,'median_lcp_ms':statistics.median(x['lcp'] for x in samples),'median_fcp_ms':statistics.median(x['paint'] for x in samples),'median_cls':statistics.median(x['cls'] for x in samples),'median_blocking_proxy_ms':statistics.median(x['blocking_proxy_ms'] for x in samples)})
  browser.close()
 server.shutdown()
 (a.output/f'{a.label}.json').write_text(json.dumps({'scope':'Chromium lab with mocked catalog endpoints; not Lighthouse or field CWV','label':a.label,'devices':results},indent=2))
 print(json.dumps([{k:v for k,v in r.items() if k!='samples'} for r in results],indent=2))
if __name__=='__main__':main()
