import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def test_agent_rules_exist_and_protect_production():
    text = (ROOT / "AGENTS.md").read_text()
    assert "explicit owner approval" in text
    assert "Never fabricate" in text

def test_security_scan_runs_clean_on_repo():
    r = subprocess.run([sys.executable, "scripts/security_scan.py"],
                       cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert "scan done:" in r.stdout
    assert r.returncode == 0, r.stdout
