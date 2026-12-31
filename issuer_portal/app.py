"""
issuer_portal/app.py — Service A: Issuer Portal (Port 5000)
Target users: MasterAdmin, Institutes, Companies.

Responsibilities:
  - MasterAdmin login, register institutes/companies (with on-chain addIssuer)
  - Institute/Company login
  - Issue certificates (blockchain tx + Mongo + QR + file storage)
  - View issued certificates
  - Register students
"""
import os
import sys
import re
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Allow imports from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from shared.db import (
    col_admins, col_institutes, col_companies,
    col_students, col_certificates, is_connected,
)
from shared.auth import hash_password, verify_password
from shared.web3_client import get_contract, get_w3
from shared.utils import generate_cert_hash, make_qr_code

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "issuer_portal_secret_key_change_me")

# File storage paths (shared with client portal via same static dir)
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(PROJECT_ROOT, "static", "uploads")
QR_FOLDER = os.path.join(PROJECT_ROOT, "static", "qrcodes")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(QR_FOLDER, exist_ok=True)

STATIC_FOLDER = os.path.join(PROJECT_ROOT, "static")
TEMPLATE_FOLDER = os.path.join(os.path.dirname(__file__), "templates")
app.static_folder = STATIC_FOLDER
app.template_folder = TEMPLATE_FOLDER


# ═══════════════════════ Helpers ═══════════════════════

def login_required(f):
    """Decorator: redirect to login if no session."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def clean_eth_address(addr_str: str, w3):
    """Extract a 42-char hex address from string and convert to checksum format."""
    if not addr_str:
        return None
    match = re.search(r'0x[a-fA-F0-9]{40}', addr_str.strip())
    if not match:
        return None
    raw_addr = match.group(0)
    try:
        return w3.to_checksum_address(raw_addr)
    except Exception:
        return raw_addr


def _resolve_issuer_account():
    """
    Return the Ethereum address mapped to the current logged-in issuer.
    MasterAdmin → accounts[0]
    Institutes  → accounts[1 …]  (stored in their Mongo document)
    Companies   → accounts[1 …]  (stored in their Mongo document)
    """
    role = session.get("role")
    w3 = get_w3()
    if role == "master_admin":
        return w3.eth.accounts[0]
    raw_wallet = session.get("eth_wallet")
    return clean_eth_address(raw_wallet, w3)


# ═══════════════════════ Routes ════════════════════════

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# ─────────────── Login / Logout ────────────────

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if not is_connected():
            flash("Database is offline.", "danger")
            return render_template("login.html")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        role     = request.form.get("role", "master_admin")   # dropdown

        if role == "master_admin":
            user = col_admins().find_one({"username": username})
        elif role == "institute":
            user = col_institutes().find_one({"email": username})
        elif role == "company":
            user = col_companies().find_one({"email": username})
        else:
            flash("Invalid role selected.", "danger")
            return render_template("login.html")

        if not user or not verify_password(password, user["password_hash"]):
            flash("Invalid credentials.", "danger")
            return render_template("login.html")

        session["user_id"]   = str(user["_id"])
        session["user_name"] = user.get("name") or user.get("username")
        session["role"]      = role
        if role in ("institute", "company"):
            session["eth_wallet"] = user.get("eth_wallet_address", "")

        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "success")
    return redirect(url_for("login"))


# ─────────────── Dashboard ─────────────────────

@app.route("/dashboard")
@login_required
def dashboard():
    role = session.get("role")
    certs = []
    students = []
    institutes = []
    companies = []

    if is_connected():
        if role == "master_admin":
            certs = list(col_certificates().find())
            students = list(col_students().find())
            institutes = list(col_institutes().find())
            companies = list(col_companies().find())
        else:
            # Issuers see only their own certificates
            certs = list(col_certificates().find({"issuer_id": session["user_id"]}))
            students = list(col_students().find())

    return render_template(
        "dashboard.html",
        role=role,
        user_name=session.get("user_name"),
        certs=certs,
        students=students,
        institutes=institutes,
        companies=companies,
    )


# ─────────────── MasterAdmin: Register Issuer ──

@app.route("/register_issuer", methods=["POST"])
@login_required
def register_issuer():
    if session.get("role") != "master_admin":
        flash("Only MasterAdmin can register issuers.", "danger")
        return redirect(url_for("dashboard"))

    if not is_connected():
        flash("MongoDB is offline.", "danger")
        return redirect(url_for("dashboard"))

    issuer_type  = request.form.get("issuer_type", "").strip()       # "institute" or "company"
    name         = request.form.get("name", "").strip()
    email        = request.form.get("email", "").strip()
    password     = request.form.get("password", "").strip()
    raw_wallet   = request.form.get("eth_wallet_address", "").strip()

    if issuer_type not in ("institute", "company"):
        flash("Issuer type must be 'institute' or 'company'.", "danger")
        return redirect(url_for("dashboard"))

    contract, w3 = get_contract()
    clean_wallet = clean_eth_address(raw_wallet, w3)
    if not clean_wallet:
        flash("Invalid Ethereum address format. Please paste a valid 42-character address (e.g. 0x...).", "danger")
        return redirect(url_for("dashboard"))

    collection = col_institutes() if issuer_type == "institute" else col_companies()

    if collection.find_one({"email": email}):
        flash(f"An {issuer_type} with that email already exists.", "warning")
        return redirect(url_for("dashboard"))

    # On-chain: authorize this address as an issuer
    if contract and w3.is_connected() and clean_wallet:
        try:
            master_acct = w3.eth.accounts[0]
            tx = contract.functions.addIssuer(clean_wallet).transact({"from": master_acct})
            w3.eth.wait_for_transaction_receipt(tx)
        except Exception as e:
            flash(f"Blockchain error while authorizing issuer: {e}", "danger")
            return redirect(url_for("dashboard"))
    else:
        flash("Blockchain unavailable — issuer registered off-chain only.", "warning")

    collection.insert_one({
        "name":               name,
        "email":              email,
        "password_hash":      hash_password(password),
        "eth_wallet_address": clean_wallet,
        "created_at":         datetime.now(),
    })
    flash(f"{issuer_type.title()} '{name}' registered successfully!", "success")
    return redirect(url_for("dashboard"))


# ─────────────── Register Student ──────────────

@app.route("/register_student", methods=["POST"])
@login_required
def register_student():
    if not is_connected():
        flash("MongoDB is offline.", "danger")
        return redirect(url_for("dashboard"))

    student_id = request.form.get("student_id", "").strip()
    name       = request.form.get("name", "").strip()
    email      = request.form.get("email", "").strip()
    password   = request.form.get("password", "").strip()
    department = request.form.get("department", "").strip()
    grad_year  = request.form.get("grad_year", "").strip()
    cgpa       = request.form.get("cgpa", "").strip()

    if col_students().find_one({"student_id": student_id}):
        flash("Student ID already exists!", "warning")
        return redirect(url_for("dashboard"))

    col_students().insert_one({
        "student_id":    student_id,
        "name":          name,
        "email":         email,
        "password_hash": hash_password(password),
        "department":    department,
        "grad_year":     grad_year,
        "cgpa":          cgpa,
        "created_at":    datetime.now(),
    })
    flash(f"Student '{name}' registered successfully!", "success")
    return redirect(url_for("dashboard"))


# ─────────────── Issue Certificate ─────────────

@app.route("/issue_certificate", methods=["POST"])
@login_required
def issue_certificate():
    contract, w3 = get_contract()
    if not contract or not w3.is_connected():
        flash("Blockchain is not connected or contract not deployed.", "danger")
        return redirect(url_for("dashboard"))

    student_id  = request.form.get("student_id", "").strip()
    name        = request.form.get("name", "").strip()
    department  = request.form.get("department", "").strip()
    cgpa        = request.form.get("cgpa", "").strip()
    passing_year = request.form.get("passing_year", "").strip()
    distinction = request.form.get("distinction", "").strip()

    cert_pdf     = request.files.get("cert_pdf")
    student_photo = request.files.get("student_photo")

    if not cert_pdf or not student_photo:
        flash("Upload both Certificate PDF and Student Photo.", "warning")
        return redirect(url_for("dashboard"))

    # Verify student exists in the database
    student_doc = None
    if is_connected():
        student_doc = col_students().find_one({
            "$or": [
                {"student_id": {"$regex": f"^{re.escape(student_id)}$", "$options": "i"}},
                {"email": {"$regex": f"^{re.escape(student_id)}$", "$options": "i"}},
            ]
        })
    if not student_doc:
        flash(f"Student '{student_id}' does not exist in the database. Certificates can only be issued to students who exist in the database.", "danger")
        return redirect(url_for("dashboard"))

    # Save files
    cert_filename  = secure_filename(f"{student_id}_cert_{cert_pdf.filename}")
    photo_filename = secure_filename(f"{student_id}_photo_{student_photo.filename}")
    cert_path  = os.path.join(UPLOAD_FOLDER, cert_filename)
    photo_path = os.path.join(UPLOAD_FOLDER, photo_filename)

    cert_bytes = cert_pdf.read()
    with open(cert_path, "wb") as f:
        f.write(cert_bytes)
    student_photo.save(photo_path)

    # Compute hash
    cert_hash = generate_cert_hash(student_id, name, department, cert_bytes)

    # Resolve the issuer's Ethereum account
    issuer_acct = _resolve_issuer_account()
    if not issuer_acct:
        flash("No Ethereum account mapped to your profile.", "danger")
        return redirect(url_for("dashboard"))

    # ── Atomic-ish flow: Prepare Mongo doc → blockchain tx → confirm Mongo ──

    # 1. Prepare the Mongo certificate document (not yet committed)
    cert_doc = {
        "student_id":   student_id,
        "name":         name,
        "department":   department,
        "cgpa":         cgpa,
        "passing_year": passing_year,
        "distinction":  distinction,
        "cert_hash":    cert_hash,
        "tx_hash":      None,                   # filled after chain confirmation
        "cert_pdf":     cert_filename,
        "student_photo": photo_filename,
        "qr_code":      None,
        "issue_date":   None,
        "issuer_id":    session["user_id"],
        "issuer_type":  session["role"],
        "issuer_name":  session.get("user_name", ""),
        "status":       "PENDING",              # mark pending until confirmed
    }

    if is_connected():
        col_certificates().insert_one(cert_doc)
        pending_id = cert_doc["_id"]
    else:
        flash("MongoDB offline — cannot issue.", "danger")
        return redirect(url_for("dashboard"))

    # 2. Send blockchain transaction
    try:
        tx_hash = contract.functions.issueCertificate(
            student_id, name, department, cert_hash
        ).transact({"from": issuer_acct})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        tx_hash_hex = receipt.transactionHash.hex()
    except Exception as e:
        # Roll back the pending Mongo record
        col_certificates().delete_one({"_id": pending_id})
        flash(f"Blockchain Error: {e}", "danger")
        return redirect(url_for("dashboard"))

    # 3. Generate QR and finalize Mongo record
    qr_filename = f"{student_id}_qr.png"
    qr_full_path = os.path.join(QR_FOLDER, qr_filename)
    make_qr_code(cert_hash, qr_full_path)

    col_certificates().update_one(
        {"_id": pending_id},
        {"$set": {
            "tx_hash":    tx_hash_hex,
            "qr_code":    qr_filename,
            "issue_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "status":     "CONFIRMED",
        }},
    )

    flash("Certificate issued & recorded on Blockchain!", "success")
    return redirect(url_for("dashboard"))


# ─────────────── MasterAdmin: Remove Issuer ────

@app.route("/remove_issuer", methods=["POST"])
@login_required
def remove_issuer():
    if session.get("role") != "master_admin":
        flash("Only MasterAdmin can remove issuers.", "danger")
        return redirect(url_for("dashboard"))

    issuer_type = request.form.get("issuer_type", "").strip()
    issuer_email = request.form.get("issuer_email", "").strip()

    collection = col_institutes() if issuer_type == "institute" else col_companies()
    issuer = collection.find_one({"email": issuer_email})
    if not issuer:
        flash("Issuer not found.", "warning")
        return redirect(url_for("dashboard"))

    # On-chain removal
    contract, w3 = get_contract()
    raw_addr = issuer.get("eth_wallet_address", "")
    clean_addr = clean_eth_address(raw_addr, w3)
    if contract and w3.is_connected() and clean_addr:
        try:
            master_acct = w3.eth.accounts[0]
            tx = contract.functions.removeIssuer(clean_addr).transact({"from": master_acct})
            w3.eth.wait_for_transaction_receipt(tx)
        except Exception as e:
            flash(f"Blockchain error: {e}", "danger")
            return redirect(url_for("dashboard"))

    collection.delete_one({"_id": issuer["_id"]})
    flash(f"Issuer '{issuer['name']}' removed.", "success")
    return redirect(url_for("dashboard"))


# ═══════════════════════ Main ══════════════════════════

if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("ISSUER_PORT", 5000)))
