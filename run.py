"""
run.py — Launches both CertChain microservices simultaneously.

Usage:
    python run.py

Service A (Governance / Admin Portal) → http://localhost:5000
Service B (Operations / Client Portal) → http://localhost:5001
"""
import os
import sys
import subprocess

ROOT = os.path.dirname(__file__)


def main():
    print("=" * 65)
    print(" 🚀 CertChain — Decoupled RBAC Microservices Architecture")
    print("=" * 65)
    print()
    print(" [Service A] Admin Governance Portal → http://localhost:5000")
    print(" [Service B] Client Operations Portal → http://localhost:5001")
    print()
    print(" Press Ctrl+C to gracefully terminate both services.")
    print("=" * 65)

    admin_proc = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "admin_portal", "app.py")],
        cwd=ROOT,
    )
    client_proc = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "client_portal", "app.py")],
        cwd=ROOT,
    )

    try:
        admin_proc.wait()
        client_proc.wait()
    except KeyboardInterrupt:
        print("\n[*] Stopping both CertChain microservices...")
        admin_proc.terminate()
        client_proc.terminate()


if __name__ == "__main__":
    main()
