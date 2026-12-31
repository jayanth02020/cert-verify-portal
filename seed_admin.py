"""
seed_admin.py — Run ONCE after deploy_contract.py to create the MasterAdmin
record in MongoDB with a hashed password.

Usage:
    python seed_admin.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from shared.db import col_admins, is_connected
from shared.auth import hash_password

MASTER_USERNAME = "masteradmin"
MASTER_PASSWORD = "Admin@2024"          # change this before first run
MASTER_EMAIL    = "admin@certchain.local"

def main():
    if not is_connected():
        print("[!] MongoDB is offline. Start MongoDB and retry.")
        return

    admins = col_admins()
    if admins.find_one({"username": MASTER_USERNAME}):
        print(f"[*] MasterAdmin '{MASTER_USERNAME}' already exists — skipping.")
        return

    admins.insert_one({
        "username":      MASTER_USERNAME,
        "email":         MASTER_EMAIL,
        "password_hash": hash_password(MASTER_PASSWORD),
        "role":          "master_admin",
    })
    print(f"[+] MasterAdmin '{MASTER_USERNAME}' seeded successfully.")
    print(f"    Login with:  {MASTER_USERNAME} / {MASTER_PASSWORD}")
    print(f"    ** Change the password in seed_admin.py before production use **")

if __name__ == "__main__":
    main()
