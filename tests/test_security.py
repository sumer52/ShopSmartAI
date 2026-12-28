import os,tempfile,unittest,time
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import jwt
from backend.auth import verify
from backend.memory import init_memory,save_workspace,workspace,quota
from backend.engine import local_extract,rank
from fastapi import HTTPException
class SecurityTests(unittest.TestCase):
 def test_jwt_subject_and_verified(self):
  private=Ed25519PrivateKey.generate()
  origin='https://example.neonauth.test'
  claims={'sub':'alice','exp':int(time.time())+60,'iat':int(time.time()),'iss':origin,'aud':origin,'emailVerified':True}
  with patch.dict(os.environ,{'NEON_AUTH_BASE_URL':origin+'/db/auth','NEON_AUTH_JWKS_URL':origin+'/db/auth/.well-known/jwks.json'}),patch('backend.auth._keys',{'test':private.public_key()}),patch('backend.auth._expiry',time.monotonic()+60),patch('backend.auth._scope',(origin,origin+'/db/auth/.well-known/jwks.json')):
   self.assertEqual(verify(jwt.encode(claims,private,algorithm='EdDSA',headers={'kid':'test'})),'alice')
   claims['emailVerified']=False
   with self.assertRaises(HTTPException) as ex:verify(jwt.encode(claims,private,algorithm='EdDSA',headers={'kid':'test'}))
   self.assertEqual(ex.exception.status_code,403)
 def test_workspace_isolation(self):
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_FILE':d+'/test.db','AI_DAILY_LIMIT':'2'}):
   init_memory();save_workspace('alice',{'sessions':[{'title':'private'}],'saved':[],'profile':{}})
   self.assertEqual(workspace('bob')['data']['sessions'],[])
   self.assertEqual(workspace('alice')['data']['sessions'][0]['title'],'private')
   self.assertTrue(quota('alice'));self.assertTrue(quota('alice'));self.assertFalse(quota('alice'))
 def test_multilingual(self):
  for msg in ['लैपटॉप ₹60,000 कोडिंग','ల్యాప్‌టాప్ ₹60,000 కోడింగ్']:
   p=local_extract(msg,{},['Laptops']);self.assertEqual(p['category'],'Laptops');self.assertEqual(p['budget'],60000);self.assertIn('coding',p['priorities'])
 def test_laptop_threshold(self):
  def p(i,ram):return dict(id=str(i),name='Laptop '+str(i),brand='Test',category='Laptops',price=40000,currency='INR',specs={'ram_gb':str(ram),'storage_gb':'512'})
  self.assertEqual(rank([p(1,8),p(2,16)],{'priorities':['coding']})[0]['id'],'2')
