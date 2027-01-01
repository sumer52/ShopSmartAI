import os,threading,time,unittest
from unittest.mock import patch,MagicMock
os.environ.pop('DATABASE_URL',None)
from backend import catalog,auth
from backend.main import frontend_origins,ChatRequest,CompareRequest
from pydantic import ValidationError

class PoolTests(unittest.TestCase):
 def test_pool_bounded(self):
  catalog._checkout_sem[0]=None;catalog._checked_out.clear()
  made=[]
  class C:
   closed=False
   class info:
    from psycopg.pq import TransactionStatus
    transaction_status=TransactionStatus.IDLE
   def close(self):pass
   def execute(self,*a):return MagicMock(fetchone=lambda:(1,))
  def fake(url):
   c=C();made.append(c);return c
  env={'DATABASE_URL':'postgres://x','SHOPSMART_DB_POOL':'2','SHOPSMART_POOL_WAIT_S':'0.2'}
  with patch.dict(os.environ,env),patch.object(catalog,'_pg_connect',fake):
   a=catalog.connect();b=catalog.connect()
   with self.assertRaises(catalog.PoolExhausted):catalog.connect()
   self.assertEqual(len(made),2)
   catalog._release(a,True);c=catalog.connect();self.assertIs(c,a)
   catalog._release(b,True);catalog._release(c,True)
 def test_statement_timeout_kwargs(self):
  captured={}
  import sys,types
  fake=types.SimpleNamespace(connect=lambda url,**kw:captured.update(kw) or object())
  with patch.dict(sys.modules,{'psycopg':fake}):
   catalog._pg_connect('postgres://host/db')
  self.assertIn('statement_timeout=20000',captured['options'])
  self.assertIn('lock_timeout=3000',captured['options'])

class CorsTests(unittest.TestCase):
 def test_dev_origins_not_trusted_by_default(self):
  with patch.dict(os.environ,{},clear=False):
   os.environ.pop('SHOPSMART_ALLOW_DEV_ORIGINS',None)
   origins=frontend_origins('https://shopsmartai-app.vercel.app')
  self.assertNotIn('http://localhost:5173',origins)
  self.assertFalse(any('9bjr6qpen' in o for o in origins))
 def test_dev_origins_opt_in(self):
  with patch.dict(os.environ,{'SHOPSMART_ALLOW_DEV_ORIGINS':'1'}):
   self.assertIn('http://localhost:5173',frontend_origins(''))

class PayloadTests(unittest.TestCase):
 def test_preferences_cap(self):
  with self.assertRaises(ValidationError):ChatRequest(message='hi',preferences={'junk':'x'*20000})
 def test_compare_id_cap(self):
  with self.assertRaises(ValidationError):CompareRequest(ids=['x'*151,'y'])

class AuthLockTests(unittest.TestCase):
 def test_cached_key_not_blocked_by_slow_refresh(self):
  # Cached kid + fresh expiry returns without any HTTP fetch.
  auth._keys={'k1':object()};auth._expiry=time.monotonic()+300
  auth._scope=('https://auth.example','https://auth.example/jwks');auth._last_refresh=0
  with patch.dict(os.environ,{'NEON_AUTH_BASE_URL':'https://auth.example','NEON_AUTH_JWKS_URL':'https://auth.example/jwks'}),\
       patch.object(auth.jwt,'get_unverified_header',return_value={'alg':'EdDSA','kid':'k1'}),\
       patch.object(auth.jwt,'decode',return_value={'sub':'user1','emailVerified':True}),\
       patch.object(auth.httpx,'get',side_effect=AssertionError('must not fetch')):
   self.assertEqual(auth.verify('token'),'user1')
if __name__=='__main__':unittest.main()
