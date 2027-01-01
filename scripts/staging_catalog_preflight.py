"""Compare an audited SQLite catalog with a specific PostgreSQL staging branch.

Read-only: never runs migrations or writes to either database. The remote
connection is optional; pass its connection string through DATABASE_URL.
Only aggregate fingerprints and source counts are output.
"""
import argparse
import collections
import hashlib
import json
import os
import sqlite3
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

PG_FINGERPRINT = """
WITH j AS (SELECT id,payload::jsonb AS p FROM products),
normalized AS (
 SELECT id,p || jsonb_build_object(
 'price',trim_scale((p->>'price')::numeric),
 'rating',trim_scale((p->>'rating')::numeric)
 ) AS p FROM j
)
SELECT left(id,1),count(*),md5(string_agg(id||p::text,'' ORDER BY id COLLATE "C"))
FROM normalized GROUP BY 1 ORDER BY 1
"""


def pg_json(value):
    """Postgres jsonb textual ordering and numeric normalization, for the
    retained catalog's JSON objects. MD5 here detects data differences, not
    adversarial tampering or authenticity.
    """
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: (len(k.encode("utf-8")), k.encode("utf-8")))
        return "{" + ", ".join(json.dumps(k, ensure_ascii=False) + ": " + pg_json(value[k]) for k in keys) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(pg_json(v) for v in value) + "]"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def local_fingerprints(path):
    hashes = collections.defaultdict(hashlib.md5)
    counts = collections.Counter()
    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as conn:
        for product_id, payload in conn.execute("SELECT id,payload FROM products ORDER BY id"):
            raw = json.loads(payload, parse_float=Decimal)
            if "price" not in raw or "rating" not in raw:
                raise ValueError("Unsupported payload schema; abort fingerprint comparison")
            hashes[product_id[0]].update((product_id + pg_json(raw)).encode("utf-8"))
            counts[product_id[0]] += 1
    return [(bucket, counts[bucket], digest.hexdigest()) for bucket, digest in sorted(hashes.items())]


def validated_url(url, expected_host, expected_db):
    parsed = urlparse(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError("A PostgreSQL connection is required")
    if parsed.hostname != expected_host or parsed.path != "/" + expected_db:
        raise ValueError("Connection does not match the explicitly selected staging host and database")
    if not parsed.hostname:
        raise ValueError("A specific remote host is required")
    return url


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite_catalog")
    parser.add_argument("--expected-host")
    parser.add_argument("--expected-db", default="shopsmart")
    parser.add_argument("--remote", action="store_true")
    args = parser.parse_args()
    local = local_fingerprints(args.sqlite_catalog)
    report = {"local_products": sum(row[1] for row in local), "local_fingerprints": local}
    if args.remote:
        if not args.expected_host:
            parser.error("--remote requires --expected-host")
        import psycopg
        url = validated_url(os.environ.get("DATABASE_URL", ""), args.expected_host, args.expected_db)
        # Do not print the connection URL. Verify certificates and hostname.
        with psycopg.connect(url, sslmode="verify-full", connect_timeout=15) as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            remote = conn.execute(PG_FINGERPRINT).fetchall()
            report["remote_products"] = sum(row[1] for row in remote)
            report["remote_fingerprints"] = remote
            report["matches"] = local == remote
            report["master_versions"] = [row[0] for row in conn.execute("SELECT version FROM master_schema_version ORDER BY version")]
    print(json.dumps(report, indent=2))
    if args.remote and not report["matches"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
