"""Browser E2E with a simulated Neon identity provider, real signed JWT checks
and real application routes on disposable SQLite. No account or OTP is sent.
"""
import argparse
import json
import os
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

import httpx
import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from playwright.sync_api import sync_playwright, expect

from backend.catalog import ingest

ORIGIN = 'https://authfixture.invalid'
BASE = ORIGIN + '/auth'
PASSWORD = 'test-only-password'


def run(output, browsers):
    key = Ed25519PrivateKey.generate()
    public = json.loads(jwt.algorithms.OKPAlgorithm.to_jwk(key.public_key()))
    public.update(kid='local-fixture', alg='EdDSA', use='sig')
    def token(subject, **changes):
        now = int(time.time())
        return jwt.encode({'sub':subject, 'iat':now, 'exp':now+600, 'iss':ORIGIN,
                           'aud':ORIGIN, 'emailVerified':True, **changes}, key,
                          algorithm='EdDSA', headers={'kid':'local-fixture'})

    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
        'DATABASE_URL':'','SQLITE_FILE':tmp+'/auth-test.sqlite','GROQ_API_KEY':'',
        'TAVILY_API_KEY':'','NEON_AUTH_BASE_URL':BASE,
        'NEON_AUTH_JWKS_URL':BASE+'/.well-known/jwks.json'}):
        ingest([dict(id='0'*23+'1',name='Synthetic phone fixture',category='Smartphones',
                     brand='Fixture',price=12000,currency='INR',specs={},source='https://www.kaggle.com/datasets/example/synthetic-fixture',
                     license='Synthetic test only',snapshot='2025',product_url='',rating=None)])
        from backend.main import app
        from backend import auth
        real_get = httpx.get
        def jwks(url, *args, **kwargs):
            if url == BASE+'/.well-known/jwks.json':
                return httpx.Response(200,json={'keys':[public]},request=httpx.Request('GET',url))
            return real_get(url,*args,**kwargs)
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        url=f'http://127.0.0.1:{port}'
        server=uvicorn.Server(uvicorn.Config(app,log_level='error'))
        results=[]
        with patch.object(auth.httpx,'get',side_effect=jwks):
            thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
            thread.start()
            try:
                for _ in range(160):
                    if server.started:break
                    time.sleep(.05)
                else:raise RuntimeError('Fixture API did not start')
                with httpx.Client(base_url=url,trust_env=False) as client:
                    alice=token('fixture-api-alice')
                    bob=token('fixture-api-bob')
                    header=lambda t,epoch=None:{'Authorization':'Bearer '+t,**({'X-ShopSmart-Workspace-Epoch':epoch} if epoch else {})}
                    assert client.get('/api/workspace').status_code==401
                    assert client.get('/api/workspace',headers=header(token('unverified',emailVerified=False))).status_code==403
                    assert client.get('/api/workspace',headers=header(token('expired',exp=int(time.time())-100))).status_code==401
                    assert client.get('/api/workspace',headers=header(token('wrong-aud',aud='wrong'))).status_code==401
                    a=client.get('/api/workspace',headers=header(alice)).json()['epoch']
                    b=client.get('/api/workspace',headers=header(bob)).json()['epoch']
                    assert client.put('/api/workspace',headers=header(alice),json={'sessions':[]}).status_code==428
                    assert client.put('/api/workspace',headers=header(alice,a),json={'profile':{'name':'private fixture'}}).status_code==200
                    assert client.get('/api/workspace',headers=header(bob)).json()['data']['profile']=={}
                    sid=client.post('/api/chat',headers=header(alice,a),json={'message':'Show phones under 15000'}).json()['session_id']
                    assert client.post('/api/chat',headers=header(bob,b),json={'message':'Show more','session_id':sid}).status_code==403
                    response=client.post('/api/chat/stream',headers=header(bob,b),json={'message':'Show more','session_id':sid})
                    assert json.loads(response.text.splitlines()[-1])['status']==403
                    erased=client.post('/api/workspace/erase',headers=header(alice,a),json={'confirmation':'ERASE_SHOPPING_DATA'})
                    assert erased.status_code==200 and erased.json()['epoch']!=a
                    assert client.put('/api/workspace',headers=header(alice,a),json={'sessions':[]}).status_code==409
                    assert client.post('/api/chat',headers=header(alice,erased.json()['epoch']),json={'message':'Show more','session_id':sid}).status_code==404

                with sync_playwright() as pw:
                    for name in browsers:
                        # Independent identities prevent prior browser test state from becoming the next fixture.
                        alice_name=f'fixture-{name}-alice';bob_name=f'fixture-{name}-bob'
                        options={'headless':True}
                        if name=='chromium' and os.getenv('SHOPSMART_CHROMIUM'):
                            options.update(executable_path=os.environ['SHOPSMART_CHROMIUM'],args=['--no-sandbox'])
                        browser=getattr(pw,name).launch(**options)
                        context=browser.new_context(viewport={'width':1280,'height':900},reduced_motion='reduce')
                        current={'subject':None, 'fail_sign_out':False}
                        events=[]
                        def provide(route):
                            request=route.request
                            path=urlparse(request.url).path
                            headers={'access-control-allow-origin':url,'access-control-allow-credentials':'true',
                                     'access-control-allow-headers':request.headers.get('access-control-request-headers','content-type'),
                                     'access-control-allow-methods':'GET,POST,OPTIONS'}
                            if request.method=='OPTIONS':
                                route.fulfill(status=204,headers=headers);return
                            subject=current['subject']
                            def identity(s):
                                return {'id':s,'email':s+'@example.test','name':s,'emailVerified':True,
                                        'createdAt':'2025-01-01T00:00:00Z','updatedAt':'2025-01-01T00:00:00Z','image':None}
                            if path.endswith('/sign-in/email'):
                                data=request.post_data_json
                                assert data['password']==PASSWORD
                                subject=data['email'].split('@')[0]
                                current['subject']=subject
                                body={'user':identity(subject),'token':'fixture-session','redirect':False}
                            elif path.endswith('/get-session'):
                                body={'user':identity(subject),'session':{'id':'fixture','userId':subject,
                                      'token':'fixture-session','expiresAt':'2035-01-01T00:00:00Z',
                                      'createdAt':'2025-01-01T00:00:00Z','updatedAt':'2025-01-01T00:00:00Z'}} if subject else None
                            elif path.endswith('/token'):
                                body={'token':token(subject)} if subject else {'message':'No session'}
                            elif path.endswith('/sign-out'):
                                if current['fail_sign_out']:
                                    route.fulfill(status=503,headers=headers,content_type='application/json',
                                                  body=json.dumps({'message':'Simulated provider outage'}))
                                    return
                                current['subject']=None;body={'success':True}
                            else:
                                raise AssertionError('Unexpected simulated provider endpoint: '+path)
                            events.append(path.rsplit('/',1)[-1])
                            route.fulfill(status=200,headers=headers,content_type='application/json',body=json.dumps(body))
                        context.route(ORIGIN+'/**',provide)
                        page=context.new_page()
                        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(url+'/app')
                        expect(page.get_by_text('Catalog mode',exact=True)).to_be_visible(timeout=20000)
                        page.wait_for_function("document.getElementById('accountName').textContent==='Guest workspace'")
                        # Wait for SDK session initialization, not just initial guest markup.
                        page.wait_for_timeout(500)
                        def sign_in(username):
                            page.locator('#account').click()
                            expect(page.get_by_role('heading',name='Sign in to ShopSmart AI')).to_be_visible()
                            page.locator('input[name=email]').fill(username+'@example.test')
                            page.locator('input[name=password]').fill(PASSWORD)
                            page.get_by_role('button',name='Sign in',exact=True).click()
                            expect(page.locator('#accountName')).to_have_text(username,timeout=20000)
                            expect(page.locator('#syncStatus')).to_have_text('Cloud memory synced')
                        def sign_out():
                            page.locator('#account').click()
                            page.get_by_role('button',name='Sign out',exact=True).click()
                            expect(page.locator('#accountName')).to_have_text('Guest workspace')
                        sign_in(alice_name)
                        page.locator('#input').fill('What is RAM?')
                        with page.expect_response(lambda r: '/api/chat/stream' in r.url) as chat:
                            page.locator('#send').click()
                        assert chat.value.status==200
                        expect(page.locator('#messages .response')).to_have_count(1,timeout=20000)
                        expect(page.locator('#syncStatus')).to_have_text('Cloud memory synced',timeout=20000)
                        expect(page.locator('#history .history-item')).to_have_count(1)
                        page.reload()
                        expect(page.locator('#accountName')).to_have_text(alice_name,timeout=20000)
                        expect(page.locator('#history .history-item')).to_have_count(1)
                        page.locator('#history .history-item').first.click()
                        expect(page.locator('#messages .response')).to_have_count(1)
                        current['fail_sign_out']=True
                        page.locator('#account').click()
                        page.get_by_role('button',name='Sign out',exact=True).click()
                        expect(page.get_by_text('Sign out not confirmed. Please try again.',exact=True)).to_be_visible(timeout=20000)
                        expect(page.locator('#accountName')).to_have_text(alice_name)
                        current['fail_sign_out']=False
                        page.locator('#closeModal').click()
                        sign_out()
                        expect(page.locator('#history .history-item')).to_have_count(0)
                        sign_in(bob_name)
                        expect(page.locator('#history .history-item')).to_have_count(0)
                        sign_out()
                        sign_in(alice_name)
                        expect(page.locator('#history .history-item')).to_have_count(1)
                        assert not errors,errors
                        results.append({'browser':name,'simulated_sign_in':True,'signed_api_chat':True,
                                        'cloud_save_reload':True,'failed_signout_retains_account':True,'signed_out_history_hidden':True,
                                        'other_account_isolated':True,'returning_account_history':True,
                                        'js_errors':0})
                        print('PASS simulated account workflow:',name,flush=True)
                        context.close();browser.close()
            finally:
                server.should_exit=True;thread.join(timeout=10)
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps({'scope':'Disposable SQLite; simulated identity provider (not live Neon Auth, no real OTP); actual signed JWT validation and actual frontend/backend',
          'http_assertions':12,'browser_workflows':results},indent=2))
        print('PASS signed HTTP session tests and',len(results),'simulated browser auth workflows')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--browsers',nargs='+',default=['chromium','firefox','webkit'],choices=['chromium','firefox','webkit'])
    args=parser.parse_args()
    run(args.output,args.browsers)
