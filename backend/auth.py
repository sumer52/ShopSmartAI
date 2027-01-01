"""Validate signed Neon Auth EdDSA JWTs with issuer-scoped JWKS caching."""
from fastapi import HTTPException, Request
from urllib.parse import urlparse
import os,time,threading
import jwt,httpx
from backend.session_security import GUEST_PREFIX

_lock=threading.Lock()
_keys={}
_expiry=0.0
_scope=None
_last_refresh=0.0

def _origin(url):
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.fragment or p.query:
        raise ValueError('Invalid HTTPS auth configuration')
    return f'{p.scheme}://{p.netloc}'

def verify(token:str):
    global _expiry,_keys,_scope,_last_refresh
    base=os.getenv('NEON_AUTH_BASE_URL','')
    jwks=os.getenv('NEON_AUTH_JWKS_URL','')
    if not base or not jwks:raise HTTPException(503,'Account service not configured')
    try:
        origin=_origin(base)
        if _origin(jwks)!=origin:raise ValueError()
    except ValueError:raise HTTPException(503,'Account service configuration invalid')
    try:
        header=jwt.get_unverified_header(token)
        kid=header.get('kid')
        if header.get('alg')!='EdDSA' or not isinstance(kid,str) or not 1<=len(kid)<=200:raise ValueError()
        with _lock:
            stamp=time.monotonic()
            if _scope!=(origin,jwks):
                _keys={};_expiry=0.0;_last_refresh=0.0;_scope=(origin,jwks)
            key=_keys.get(kid) if stamp<_expiry else None
            refresh=key is None
            if refresh:
                # Throttle junk kid requests, even when upstream fails.
                # Claim the refresh slot under lock, fetch outside it so a
                # slow JWKS endpoint cannot serialize every signed-in user.
                if _last_refresh and stamp-_last_refresh<10:
                    key=_keys.get(kid)  # serve stale during throttle window
                    refresh=False
                else:_last_refresh=stamp
        if refresh:
            response=httpx.get(jwks,timeout=httpx.Timeout(5.0,connect=3.0),follow_redirects=False);response.raise_for_status()
            entries=response.json().get('keys',[])
            if not isinstance(entries,list) or len(entries)>32:raise ValueError()
            keys={}
            for entry in entries:
                if not isinstance(entry,dict) or entry.get('kty')!='OKP' or entry.get('crv')!='Ed25519' or entry.get('alg','EdDSA')!='EdDSA' or entry.get('use','sig')!='sig':continue
                name=entry.get('kid')
                if not isinstance(name,str) or not 1<=len(name)<=200:continue
                if name in keys:raise ValueError()
                keys[name]=jwt.PyJWK(entry).key
            with _lock:
                if _scope==(origin,jwks):_keys=keys;_expiry=time.monotonic()+300
                key=_keys.get(kid)
        if not key:raise ValueError()
        claims=jwt.decode(token,key,algorithms=['EdDSA'],issuer=origin,audience=origin,options={'require':['sub','exp','iat','iss','aud']},leeway=10)
        if not isinstance(claims.get('sub'),str) or not claims['sub'].strip() or len(claims['sub'])>160 or claims['sub'].startswith(GUEST_PREFIX):raise ValueError()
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
    if not user:raise HTTPException(401,'Sign in to use cloud memory. Guest chat works without an account.',headers={'X-ShopSmart-Auth':'sign-in-required'})
    return user
