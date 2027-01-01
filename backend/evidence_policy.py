"""Source access gate, not a substitute for an independent rights review.

A recorded license is only a claim supplied by the importer. Restricted or
unrecognized evidence must not be returned by the normal application. Local
noncommercial experiments require explicit opt-in and an isolated SQLite file.
"""
import os,re

def local_research():
    return (os.getenv('SHOPSMART_LOCAL_RESEARCH_EVIDENCE','').lower()=='true'
            and not os.getenv('DATABASE_URL') and bool(os.getenv('SQLITE_FILE')))

def access(license_, *, factual_chart=False):
    text=' '.join(str(license_ or '').casefold().split())
    if not text:
        return False
    # Restricted sources must fail closed, including misleading permissive prefixes.
    if re.search(r'non[\s-]?commercial|\bby[\s-]?nc\b|\bresearch.only\b|\beducational.only\b|\bby[\s-]?nd\b|\bno derivatives\b|\bprivate\b|\bunknown\b|\bunverified\b',text):
        return local_research()
    if factual_chart and text=='published factual measurement references; no general content redistribution rights asserted':
        return True
    return bool(re.match(r'^(?:cc0(?:\b|$)|cc by(?:-sa)?\s+(?:[1234]\.0)\b|mit\b|apache(?:-2\.0| 2\.0)\b|public domain\b)',text))
