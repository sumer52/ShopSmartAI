#!/usr/bin/env python3
"""Read-only secret/risky-pattern scan for ShopSmart AI.

No network, no installs, no writes. Exit 1 if a high-confidence
secret shape is found; other findings are warnings to review.
"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET = [
    (r"sk-[A-Za-z0-9]{20,}", "OpenAI-style key"),
    (r"gsk_[A-Za-z0-9]{20,}", "Groq-style key"),
    (r"ghp_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"-----BEGIN (RSA |EC )?PRIVATE KEY-----", "private key"),
]
WARN = [
    (r"\beval\s*\(", "eval()"),
    (r"dangerouslySetInnerHTML", "dangerouslySetInnerHTML"),
    (r"allow_origins\s*=\s*\[\s*[\"']\*[\"']\s*\]", "wildcard CORS"),
]
SKIP = {".git", "node_modules", "dist", "__pycache__"}
TEXT = {".py", ".js", ".mjs", ".json", ".md", ".html", ".css", ".yml",
        ".yaml", ".toml", ".txt", ".sh", ".sql", ".example"}

def files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT,
                             capture_output=True, text=True, timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return [ROOT / p for p in out.stdout.splitlines()]
    except Exception:
        pass
    return [p for p in ROOT.rglob("*") if p.is_file()
            and not SKIP & set(p.parts)]

def main():
    bad = warn = 0
    for p in files():
        if p.suffix not in TEXT and p.name != ".env.example":
            continue
        if p.resolve() == Path(__file__).resolve():
            continue
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        for m in re.finditer(r"postgres(?:ql)?://([^:\s]+):([^@\s]+)@([^/\s'\"]+)", text):
            user, pw, host = m.groups()
            if host.split(":")[0] in {"127.0.0.1", "localhost", "host"} \
                    or host.endswith(".invalid") or pw in {"p", "password", "test"}:
                continue
            print(f"SECRET? {p.relative_to(ROOT)}: DB URL with password"); bad += 1
        for pat, label in SECRET:
            if re.search(pat, text):
                print(f"SECRET? {p.relative_to(ROOT)}: {label}"); bad += 1
        for pat, label in WARN:
            if re.search(pat, text):
                print(f"review  {p.relative_to(ROOT)}: {label}"); warn += 1
    print(f"scan done: {bad} secret-shaped, {warn} review warnings")
    print("manual dependency audits: pip-audit -r requirements.txt ; "
          "cd frontend && npm audit")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
