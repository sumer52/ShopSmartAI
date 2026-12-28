"""Adversarial HTTP tests and transactional erasure races on disposable databases."""
import hashlib,json,os,tempfile,threading,unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.catalog import ingest,transaction,adapt
from backend.main import app
from backend import master
from backend.memory import workspace,save_workspace,erase_workspace
from backend.session_security import GUEST_HEADER,GUEST_PREFIX,StaleWorkspace,SessionMissing,guard_epoch

def fixture(i,name,cat,price):
 return dict(id=f'{i:024x}',name=name,category=cat,brand=name.split()[0],price=price,currency='INR',specs={},source='https://www.kaggle.com/datasets/example/test-fixture',license='CC0 (synthetic test only)',snapshot='2025',product_url='',rating=None)

class SessionSecurityTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':self.tmp.name+'/test.sqlite','GROQ_API_KEY':'','TAVILY_API_KEY':''});self.env.start()
  ingest([fixture(1,'Nike running shoes','Fashion & Accessories',1200),fixture(2,'Puma running shoes','Fashion & Accessories',1500),fixture(3,'Cotton dress','Fashion & Accessories',1300)])
  self.rate=patch('backend.main.guest_limit');self.rate.start()
  self.client=TestClient(app);self.client.__enter__()
  self.a={GUEST_HEADER:'a'*64};self.b={GUEST_HEADER:'b'*64}
 def tearDown(self):
  self.client.__exit__(None,None,None);self.rate.stop();self.env.stop();self.tmp.cleanup()
 def make_guest(self):
  response=self.client.post('/api/chat',headers=self.a,json={'message':'shoes under 2000'})
  self.assertEqual(response.status_code,200,response.text)
  return response.json()['session_id']
 def test_guest_header_required_and_hash_only(self):
  for h in ({},{GUEST_HEADER:'x'*64},{GUEST_HEADER:'a'*63}):
   self.assertEqual(self.client.post('/api/chat',headers=h,json={'message':'shoes'}).status_code,401)
  sid=self.make_guest()
  with transaction() as c:owner=c.execute('SELECT owner_id FROM chat_sessions WHERE id=?',(sid,)).fetchone()[0]
  self.assertEqual(owner,GUEST_PREFIX+hashlib.sha256(('a'*64).encode()).hexdigest())
  self.assertNotIn('a'*64,owner)
 def test_cross_guest_chat_stream_compare_bundle_delete(self):
  sid=self.make_guest()
  msg={'message':'Show five more products','session_id':sid}
  self.assertEqual(self.client.post('/api/chat',headers=self.b,json=msg).status_code,403)
  events=[json.loads(v) for v in self.client.post('/api/chat/stream',headers=self.b,json=msg).text.splitlines()]
  self.assertEqual(events[-1]['status'],403);self.assertNotIn('data',events[-1])
  ids=[f'{i:024x}' for i in (1,2)]
  self.assertEqual(self.client.post('/api/compare',headers=self.b,json={'ids':ids,'session_id':sid}).status_code,403)
  self.assertEqual(self.client.post('/api/v3/bundles',headers=self.b,json={'categories':['Footwear','Clothing'],'budget':5000,'session_id':sid}).status_code,403)
  self.assertEqual(self.client.delete('/api/chat/sessions/'+sid,headers=self.b).status_code,403)
  self.assertEqual(self.client.post('/api/chat',headers=self.a,json=msg).status_code,200)
  self.assertEqual(self.client.delete('/api/chat/sessions/'+sid,headers=self.a).status_code,200)
  self.assertEqual(self.client.post('/api/chat',headers=self.a,json=msg).status_code,404)
 def test_legacy_unbound_sessions_not_claimed(self):
  sid=master.session_save(None,None,{'criteria':{'category':'Laptops'}})
  self.assertEqual(self.client.post('/api/chat',headers=self.a,json={'message':'show more','session_id':sid}).status_code,403)
  self.assertEqual(self.client.delete('/api/chat/sessions/'+sid,headers=self.a).status_code,403)
  self.assertIsNotNone(master.session_get(sid,None))
 def test_stale_generation_rejects_all_db_mutations(self):
  a='account-a';b='account-b';old=workspace(a)['epoch'];other=workspace(b)['epoch']
  sid=master.session_save(None,a,{},epoch=old);other_sid=master.session_save(None,b,{},epoch=other)
  save_workspace(a,{'saved':['old']},old);save_workspace(b,{'saved':['other']},other)
  new=erase_workspace(a,old)['epoch'];self.assertNotEqual(old,new)
  for mutate in (lambda:save_workspace(a,{'saved':['stale']},old),lambda:master.session_save(None,a,{},epoch=old),lambda:master.session_save(sid,a,{},epoch=old),lambda:master.session_delete(sid,a,old),lambda:master.session_record_bundles(sid,a,[],old),lambda:erase_workspace(a,old)):
   with self.assertRaises(StaleWorkspace):mutate()
  self.assertEqual(workspace(a)['data']['saved'],[])
  self.assertIsNone(master.session_get(sid,a))
  self.assertEqual(workspace(b)['data']['saved'],['other']);self.assertIsNotNone(master.session_get(other_sid,b))
  self.assertTrue(master.session_save(None,a,{},epoch=new))
 def test_inflight_write_before_erase_is_removed(self):
  # Real SQLite transactions from two connections. The erase operation waits
  # until the first write releases the same epoch row/write lock.
  user='race-user';epoch=workspace(user)['epoch'];locked=threading.Event();release=threading.Event()
  def writer():
   with transaction() as c:
    guard_epoch(c,user,epoch)
    c.execute(adapt('INSERT INTO workspaces(user_id,payload,updated_at) VALUES (?,?,?)'),(user,'{"saved":["before erase"]}','test'))
    locked.set()
    if not release.wait(5):raise RuntimeError('test synchronization timed out')
  with ThreadPoolExecutor(max_workers=2) as pool:
   w=pool.submit(writer);self.assertTrue(locked.wait(5))
   d=pool.submit(erase_workspace,user,epoch)
   release.set();w.result(timeout=10);result=d.result(timeout=10)
  self.assertNotEqual(epoch,result['epoch']);self.assertEqual(workspace(user)['data']['saved'],[])
  with self.assertRaises(StaleWorkspace):save_workspace(user,{'saved':['after erase']},epoch)
