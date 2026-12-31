"""Account-isolated workspace data and database-backed Groq usage caps."""
from backend.catalog import transaction,adapt
from datetime import datetime,timezone
import json,os
from fastapi import HTTPException
from backend.session_security import ensure_epoch,guard_epoch,rotate_epoch
def init_memory():
 with transaction() as c:
  c.execute('CREATE TABLE IF NOT EXISTS workspaces (user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS workspace_epochs (user_id TEXT PRIMARY KEY, epoch TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS ai_daily_usage (user_id TEXT NOT NULL, day TEXT NOT NULL, requests INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id,day))')
def workspace(user):
 with transaction() as c:
  epoch=ensure_epoch(c,user)
  row=c.execute(adapt('SELECT payload,updated_at FROM workspaces WHERE user_id=?'),(user,)).fetchone()
 return {'data':json.loads(row[0]),'updated_at':row[1],'epoch':epoch} if row else {'data':{'sessions':[],'saved':[],'profile':{},'recent':[],'watches':[]},'updated_at':None,'epoch':epoch}
def save_workspace(user,payload,epoch=None):
 raw=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
 if len(raw.encode())>400_000:raise HTTPException(413,'Workspace is too large. Remove some saved chats.')
 stamp=datetime.now(timezone.utc).isoformat()
 with transaction() as c:
  guard_epoch(c,user,epoch)
  c.execute(adapt('INSERT INTO workspaces(user_id,payload,updated_at) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at'),(user,raw,stamp))
 return {'updated_at':stamp}
class QuotaExceeded(Exception):
 pass

def reserve(c,k,d,limit):
 row=c.execute(adapt('INSERT INTO ai_daily_usage(user_id,day,requests) VALUES (?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET requests=ai_daily_usage.requests+1 WHERE ai_daily_usage.requests<? RETURNING requests'),(k,d,limit)).fetchone()
 if not row:raise QuotaExceeded()

def quota(user,limit_override=None):
 today=datetime.now(timezone.utc).date().isoformat()
 limit=max(1,min(int(limit_override if limit_override is not None else os.getenv('AI_DAILY_LIMIT','40')),100))
 total=max(limit,min(int(os.getenv('AI_GLOBAL_DAILY_LIMIT','400')),2000))
 try:
  with transaction() as c:
   # Namespaced keys prevent a signed subject from colliding with global/guest counters.
   reserve(c,'quota:global',today,total)
   reserve(c,'quota:user:'+user,today,limit)
  return True
 except QuotaExceeded:return False

def web_quota(user=None):
 today=datetime.now(timezone.utc).date().isoformat();month=today[:7]
 daily=max(1,min(int(os.getenv('WEB_DAILY_LIMIT','20')),25))
 monthly=max(1,min(int(os.getenv('WEB_MONTHLY_LIMIT','800')),850))
 try:
  with transaction() as c:
   reserve(c,'web:global:monthly',month,monthly)
   reserve(c,'web:global:daily',today,daily)
   reserve(c,'web:user:'+user if user else 'web:guest',today,5 if user else 3)
  return True
 except QuotaExceeded:return False

def erase_workspace(user,epoch=None):
 """Erase current app shopping content for the authenticated subject only.
 Retain short-term abuse-prevention counters; do not delete the identity provider account.
 """
 with transaction() as c:
  next_epoch=rotate_epoch(c,user,epoch)
  lock=' FOR UPDATE' if os.getenv('DATABASE_URL') else ''
  sessions=c.execute(adapt('SELECT id FROM chat_sessions WHERE owner_id=?'+lock),(user,)).fetchall()
  for table in ('product_bundles','recommendation_history','comparison_history'):
   c.execute(adapt('DELETE FROM '+table+' WHERE session_id IN (SELECT id FROM chat_sessions WHERE owner_id=?)'),(user,))
  c.execute(adapt('DELETE FROM chat_sessions WHERE owner_id=?'),(user,))
  c.execute(adapt('DELETE FROM user_preferences WHERE owner_id=?'),(user,))
  c.execute(adapt('DELETE FROM workspaces WHERE user_id=?'),(user,))
 return {'deleted':True,'sessions_deleted':len(sessions),'scope':'shopping_content','identity_account_deleted':False,'quota_counters_retained':True,'epoch':next_epoch}
