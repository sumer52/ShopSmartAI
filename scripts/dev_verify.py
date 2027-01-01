#!/usr/bin/env python3
"""One-command local verification. Runs existing checks only;
installs nothing. Use --quick to skip the full backend suite."""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def run(label, cmd, cwd=ROOT):
    print(f"\n== {label}: {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=cwd)
    print(f"== {label}: exit {r.returncode}")
    return r.returncode

def main():
    quick = "--quick" in sys.argv
    codes = [run("security scan", [sys.executable, "scripts/security_scan.py"])]
    if not quick:
        codes.append(run("backend tests",
                         [sys.executable, "-m", "pytest", "tests", "-q"]))
    fe = ROOT / "frontend"
    if (fe / "node_modules").exists():
        codes.append(run("frontend check", ["npm", "run", "check"], fe))
        codes.append(run("frontend tests", ["npm", "test"], fe))
    else:
        print("\n== frontend: node_modules missing, skipped "
              "(run npm install in frontend/ first)")
    print("\nRESULT:", "PASS" if all(c == 0 for c in codes)
          else f"FAIL codes={codes}")
    return 0 if all(c == 0 for c in codes) else 1

if __name__ == "__main__":
    sys.exit(main())
