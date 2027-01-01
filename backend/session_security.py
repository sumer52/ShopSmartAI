"""Per-device guest capability and owner-scoped workspace erasure barrier."""
import hashlib,re,uuid
from fastapi import HTTPException
from backend.catalog import adapt,transaction

GUEST_PREFIX='guest:v1:'
GUEST_HEADER='X-ShopSmart-Guest'
EPOCH_HEADER='X-ShopSmart-Workspace-Epoch'
EPOCH_PATTERN=re.compile(r'[0-9a-f]{32}')
GUEST_PATTERN=re.compile(r'[0-9a-f]{64}')

class StaleWorkspace(Exception):pass
class SessionMissing(Exception):pass

def guest_owner(request):
 token=request.headers.get(GUEST_HEADER,'')
 if not GUEST_PATTERN.fullmatch(token):raise HTTPException(401,'Guest chat needs this browser\'s guest device credential (X-ShopSmart-Guest header). Reload ShopSmart AI to start a guest session, or sign in. No account is needed for guest chat; sign-in is only for cloud memory.',headers={'X-ShopSmart-Auth':'guest-device-credential-or-sign-in'})
 return GUEST_PREFIX+hashlib.sha256(token.encode('ascii')).hexdigest()

def owner_for(request,user):
 return user if user else guest_owner(request)

def epoch_for(request,user):
 if not user:return None
 value=request.headers.get(EPOCH_HEADER,'')
 if not EPOCH_PATTERN.fullmatch(value):raise HTTPException(428,'Reload your cloud workspace before making changes.')
 # Early rejection avoids unnecessary retrieval/provider calls; write transactions
 # still must repeat the check under a lock to close the erasure race.
 with transaction() as c:
  row=c.execute(adapt('SELECT epoch FROM workspace_epochs WHERE user_id=?'),(user,)).fetchone()
 if row is None or row[0]!=value:raise StaleWorkspace('Your cloud workspace changed or was erased. Reload before making changes.')
 return value

def ensure_epoch(c,user):
 c.execute(adapt('INSERT INTO workspace_epochs(user_id,epoch) VALUES (?,?) ON CONFLICT(user_id) DO NOTHING'),(user,uuid.uuid4().hex))
 # UPDATE obtains the owner row write lock on both PostgreSQL and SQLite.
 return c.execute(adapt('UPDATE workspace_epochs SET epoch=epoch WHERE user_id=? RETURNING epoch'),(user,)).fetchone()[0]

def guard_epoch(c,user,expected):
 """Acquire per-account lock and reject stale mutations in the same write transaction."""
 if expected is None:return
 row=c.execute(adapt('UPDATE workspace_epochs SET epoch=epoch WHERE user_id=? AND epoch=? RETURNING epoch'),(user,expected)).fetchone()
 if row is None:raise StaleWorkspace('Your cloud workspace changed or was erased. Reload before making changes.')

def rotate_epoch(c,user,expected=None):
 if expected is None:ensure_epoch(c,user)
 else:guard_epoch(c,user,expected)
 value=uuid.uuid4().hex
 c.execute(adapt('UPDATE workspace_epochs SET epoch=? WHERE user_id=?'),(value,user))
 return value
