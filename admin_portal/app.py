"""
admin_portal/app.py — Service A: Admin Governance Portal (Port 5000)
Strictly for Master Admin. Handles issuer onboarding and smart contract authorizations.
"""
import os
import sys
from datetime import timedelta
from functools import wraps
from bson.objectid import ObjectId
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from dotenv import load_dotenv

# Allow imports from shared module
ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT_DIR)

from shared.db import col_students, col_institutes, col_offices, is_connected
from shared.web3_client import get_contract, get_w3, clean_eth_address

load_dotenv(os.path.join(ROOT_DIR, ".env"))

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY_ADMIN", "super_secret_master_admin_key_2026")

# Unique cookie name to prevent collision with Client Portal (Port 5001) on localhost
app.config["SESSION_COOKIE_NAME"] = "certchain_admin_session"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.template_folder = os.path.join(os.path.dirname(__file__), "templates")
app.static_folder = os.path.join(ROOT_DIR, "static")

# Master Admin Credentials (Env-configured)
MASTER_ADMIN_USER = os.getenv("ADMIN_USER", "masteradmin")
MASTER_ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "Admin@2026")


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("is_master_admin"):
            flash("Admin authentication required.", "danger")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


# ──────────────── Authentication ────────────────

@app.route("/")
def index():
    if session.get("is_master_admin"):
        return redirect(url_for("view_requests"))
    return redirect(url_for("login"))


@app.route("/admin/login", methods=["GET", "POST"])
def login():
    # If already authenticated, redirect straight to requests dashboard
    if session.get("is_master_admin"):
        return redirect(url_for("view_requests"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username == MASTER_ADMIN_USER and password == MASTER_ADMIN_PASS:
            session.permanent = True
            session["is_master_admin"] = True
            session["admin_user"] = username
            flash("Welcome Master Admin.", "success")
            return redirect(url_for("view_requests"))
        flash("Invalid Master Admin credentials.", "danger")
    return render_template("login.html")


@app.route("/admin/logout")
def logout():
    session.clear()
    flash("Master Admin logged out successfully.", "info")
    return redirect(url_for("login"))


# ──────────────── Issuer Approval & Governance ────────────────

@app.route("/admin/requests", methods=["GET"])
@admin_required
def view_requests():
    """
    GET /admin/requests: Queries both institutes and offices for status == 'pending'.
    Also provides available Ganache accounts to easily assign to issuers.
    """
    if not is_connected():
        flash("MongoDB is offline.", "danger")
        return render_template("requests.html", pending_institutes=[], pending_offices=[], available_accounts=[])

    pending_institutes = list(col_institutes().find({"status": "pending"}))
    pending_offices = list(col_offices().find({"status": "pending"}))
    approved_institutes = list(col_institutes().find({"status": "approved"}))
    approved_offices = list(col_offices().find({"status": "approved"}))

    # Fetch available Ganache testnet accounts
    w3 = get_w3()
    available_accounts = []
    if w3.is_connected():
        # Exclude accounts[0] since it is reserved for MasterAdmin
        available_accounts = w3.eth.accounts[1:]

    return render_template(
        "requests.html",
        pending_institutes=pending_institutes,
        pending_offices=pending_offices,
        approved_institutes=approved_institutes,
        approved_offices=approved_offices,
        available_accounts=available_accounts,
    )


@app.route("/admin/accounts", methods=["GET"])
@admin_required
def view_accounts():
    """
    GET /admin/accounts: Query students, institutes, and offices collections.
    Render a combined dashboard showing all registered users, their status
    ('active', 'pending', 'approved', 'revoked'), and their wallet_address if applicable.
    """
    if not is_connected():
        flash("MongoDB is offline.", "danger")
        return render_template("accounts.html", students=[], institutes=[], offices=[])

    students = list(col_students().find())
    institutes = list(col_institutes().find())
    offices = list(col_offices().find())

    return render_template(
        "accounts.html",
        students=students,
        institutes=institutes,
        offices=offices,
    )


@app.route("/admin/revoke/<role>/<user_id>", methods=["POST"])
@admin_required
def revoke_account(role, user_id):
    """
    POST /admin/revoke/<role>/<user_id>:
    - If role is institute or office:
      Retrieve wallet_address from Mongo.
      Use Web3.py to call removeIssuer(wallet_address) via Master Admin account (accounts[0]).
      Wait for transaction receipt.
    - Database Action:
      Once chain confirms revocation (or immediately for student),
      update user's MongoDB document to status: 'revoked'.
    - Flash success message.
    """
    if role not in ("institute", "office", "student"):
        flash("Invalid account role.", "danger")
        return redirect(url_for("view_accounts"))

    if not is_connected():
        flash("Database is offline.", "danger")
        return redirect(url_for("view_accounts"))

    if role == "student":
        collection = col_students()
    elif role == "institute":
        collection = col_institutes()
    else:
        collection = col_offices()

    doc = collection.find_one({"_id": ObjectId(user_id)})
    if not doc:
        flash("Account not found.", "danger")
        return redirect(url_for("view_accounts"))

    # Blockchain revocation for Institutes and Offices
    if role in ("institute", "office"):
        wallet_address = doc.get("wallet_address")
        contract, w3 = get_contract()
        if wallet_address and contract and w3.is_connected():
            clean_wallet = clean_eth_address(wallet_address, w3)
            master_admin_acct = w3.eth.accounts[0]
            try:
                tx_hash = contract.functions.removeIssuer(clean_wallet).transact({"from": master_admin_acct})
                receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
                if receipt.status != 1:
                    raise Exception("Blockchain transaction reverted.")
            except Exception as err:
                flash(f"Blockchain Revocation Error: {err}", "danger")
                return redirect(url_for("view_accounts"))

    # Update MongoDB document to status: 'revoked'
    collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"status": "revoked"}}
    )

    user_name = doc.get("name") or doc.get("email")
    flash(f"Account for {role.title()} '{user_name}' has been successfully REVOKED on blockchain and database.", "success")
    return redirect(url_for("view_accounts"))


@app.route("/admin/approve/<role>/<user_id>", methods=["POST"])
@admin_required
def approve_issuer(role, user_id):
    """
    POST /admin/approve/<role>/<user_id>:
    1. Receives an unused Ganache wallet address submitted by the admin.
    2. Calls addIssuer(wallet_address) via Web3 using Master Admin account (accounts[0]).
    3. Confirms receipt and updates Mongo document: status = 'approved', wallet_address = address.
    """
    if role not in ("institute", "office"):
        flash("Invalid role specified.", "danger")
        return redirect(url_for("view_requests"))

    if not is_connected():
        flash("MongoDB is currently offline.", "danger")
        return redirect(url_for("view_requests"))

    raw_wallet = request.form.get("wallet_address", "").strip()
    contract, w3 = get_contract()

    if not contract or not w3.is_connected():
        flash("Cannot connect to Ethereum blockchain/smart contract.", "danger")
        return redirect(url_for("view_requests"))

    # Sanitize wallet address
    clean_wallet = clean_eth_address(raw_wallet, w3)
    if not clean_wallet:
        flash("Invalid Ethereum wallet address format. Please enter a valid 0x... address.", "danger")
        return redirect(url_for("view_requests"))

    collection = col_institutes() if role == "institute" else col_offices()
    doc = collection.find_one({"_id": ObjectId(user_id)})
    if not doc:
        flash("Issuer request not found.", "danger")
        return redirect(url_for("view_requests"))

    # 1. On-Chain Transaction: Master Admin (accounts[0]) calls addIssuer
    master_admin_acct = w3.eth.accounts[0]
    try:
        tx_hash = contract.functions.addIssuer(clean_wallet).transact({"from": master_admin_acct})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        if receipt.status != 1:
            raise Exception("Blockchain transaction execution reverted.")
    except Exception as err:
        flash(f"Blockchain On-Chain Authorization Failed: {err}", "danger")
        return redirect(url_for("view_requests"))

    # 2. Database Update: set status to 'approved' and store wallet_address
    collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {
            "status": "approved",
            "wallet_address": clean_wallet
        }}
    )

    flash(f"Successfully authorized {role.title()} '{doc.get('name')}' on blockchain! Wallet: {clean_wallet}", "success")
    return redirect(url_for("view_requests"))


@app.route("/admin/reject/<role>/<user_id>", methods=["POST"])
@admin_required
def reject_issuer(role, user_id):
    """Optional rejection handler."""
    if role not in ("institute", "office"):
        return redirect(url_for("view_requests"))
    collection = col_institutes() if role == "institute" else col_offices()
    collection.update_one({"_id": ObjectId(user_id)}, {"$set": {"status": "rejected"}})
    flash("Issuer registration request rejected.", "info")
    return redirect(url_for("view_requests"))


if __name__ == "__main__":
    port = int(os.getenv("ADMIN_PORT", 5000))
    app.run(debug=True, port=port)
