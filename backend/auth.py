"""Validate Neon Auth EdDSA JWTs. Only verified users get cloud memory/AI quota."""
from fastapi import HTTPException, Request
from urllib.parse import urlparse
import os,time,threading
import jwt,httpx
_lock=threading.Lock()
_keys={}
_expiry=0.0
def verify(token:str):
 global _expiry,_keys
 base=os.getenv('NEON_AUTH_BASE_URL','')
 jwks=os.getenv('NEON_AUTH_JWKS_URL','')
 if not base or not jwks:raise HTTPException(503,'Account service not configured')
 parsed=urlparse(base)
 origin=f'{parsed.scheme}://{parsed.netloc}'
 try:
  header=jwt.get_unverified_header(token)
  if header.get('alg')!='EdDSA' or not isinstance(header.get('kid'),str):raise ValueError()
  kid=header['kid']
  with _lock:
   if time.monotonic()>_expiry or kid not in _keys:
    response=httpx.get(jwks,timeout=10);response.raise_for_status()
    _keys={k['kid']:jwt.PyJWK(k).key for k in response.json().get('keys',[]) if k.get('kid')}
    _expiry=time.monotonic()+300
   key=_keys.get(kid)
  if not key:raise ValueError()
  claims=jwt.decode(token,key,algorithms=['EdDSA'],issuer=origin,audience=origin,options={'require':['sub','exp','iat','iss','aud']},leeway=10)
  if not isinstance(claims.get('sub'),str) or not claims['sub'] or len(claims['sub'])>160:raise ValueError()
  if claims.get('emailVerified') is not True:raise HTTPException(403,'Verify your email before using cloud features')
  return claims['sub']
 except HTTPException:raise
 except Exception:raise HTTPException(401,'Invalid or expired account session')
def optional_user(request:Request):
 header=request.headers.get('authorization','')
 if not header:return None
 if not header.startswith('Bearer ') or len(header)>8192:raise HTTPException(401,'Invalid session')
 return verify(header[7:])
def require_user(request:Request):
 user=optional_user(request)
 if not user:raise HTTPException(401,'Sign in to use cloud memory')
 return user
