"""Account-isolated workspace data and database-backed Groq usage caps."""
from backend.catalog import transaction,adapt
from datetime import datetime,timezone
import json,os
from fastapi import HTTPException
def init_memory():
 with transaction() as c:
  c.execute('CREATE TABLE IF NOT EXISTS workspaces (user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS ai_daily_usage (user_id TEXT NOT NULL, day TEXT NOT NULL, requests INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id,day))')
def workspace(user):
 with transaction() as c:
  row=c.execute(adapt('SELECT payload,updated_at FROM workspaces WHERE user_id=?'),(user,)).fetchone()
 return {'data':json.loads(row[0]),'updated_at':row[1]} if row else {'data':{'sessions':[],'saved':[],'profile':{}},'updated_at':None}
def save_workspace(user,payload):
 raw=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
 if len(raw.encode())>400_000:raise HTTPException(413,'Workspace is too large. Remove some saved chats.')
 stamp=datetime.now(timezone.utc).isoformat()
 with transaction() as c:
  c.execute(adapt('INSERT INTO workspaces(user_id,payload,updated_at) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at'),(user,raw,stamp))
 return {'updated_at':stamp}
def quota(user,limit_override=None):
 today=datetime.now(timezone.utc).date().isoformat()
 limit=max(1,min(int(limit_override if limit_override is not None else os.getenv('AI_DAILY_LIMIT','40')),100))
 with transaction() as c:
  row=c.execute(adapt('INSERT INTO ai_daily_usage(user_id,day,requests) VALUES (?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET requests=ai_daily_usage.requests+1 WHERE ai_daily_usage.requests<? RETURNING requests'),(user,today,limit)).fetchone()
  if not row: return False
  # Also impose a global free-tier cap, tracked in the same transaction.
  total=max(limit,min(int(os.getenv('AI_GLOBAL_DAILY_LIMIT','400')),2000))
  used=c.execute(adapt('INSERT INTO ai_daily_usage(user_id,day,requests) VALUES (?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET requests=ai_daily_usage.requests+1 WHERE ai_daily_usage.requests<? RETURNING requests'),('__global__',today,total)).fetchone()
  return bool(used)

def web_quota(user=None):
 """One basic search per credit; global/monthly and separate guest/account caps."""
 today=datetime.now(timezone.utc).date().isoformat()
 month=today[:7]
 daily=max(1,min(int(os.getenv('WEB_DAILY_LIMIT','20')),25))
 monthly=max(1,min(int(os.getenv('WEB_MONTHLY_LIMIT','800')),850))
 per_user=5 if user else 3
 def reserve(c,k,d,limit):
  return c.execute(adapt('INSERT INTO ai_daily_usage(user_id,day,requests) VALUES (?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET requests=ai_daily_usage.requests+1 WHERE ai_daily_usage.requests<? RETURNING requests'),(k,d,limit)).fetchone()
 with transaction() as c:
  return bool(reserve(c,'web:'+user if user else '__web_guest__',today,per_user) and reserve(c,'__web_daily__',today,daily) and reserve(c,'__web_monthly__',month,monthly))
