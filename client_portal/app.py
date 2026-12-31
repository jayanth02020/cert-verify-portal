"""
client_portal/app.py — Service B: Client Operations Portal (Port 5001)
Operational hub for Students (view certificates) and Institutes/Offices (issue certificates),
plus public certificate verification.
"""
import os
import sys
import re
from functools import wraps
from datetime import datetime, timedelta
from bson.objectid import ObjectId
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Allow imports from shared module
ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT_DIR)

from shared.db import col_students, col_institutes, col_offices, col_certificates, is_connected
from shared.auth import hash_password, verify_password
from shared.utils import generate_cert_hash, make_qr_code
from shared.web3_client import get_contract, get_w3, clean_eth_address

load_dotenv(os.path.join(ROOT_DIR, ".env"))

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY_CLIENT", "super_secret_client_hub_key_2026")

# Unique cookie name to prevent collision with Admin Portal (Port 5000) on localhost
app.config["SESSION_COOKIE_NAME"] = "certchain_client_session"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=7)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.template_folder = os.path.join(os.path.dirname(__file__), "templates")
app.static_folder = os.path.join(ROOT_DIR, "static")

# Storage folders
UPLOAD_FOLDER = os.path.join(ROOT_DIR, "static", "uploads")
QR_FOLDER = os.path.join(ROOT_DIR, "static", "qrcodes")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(QR_FOLDER, exist_ok=True)


# ──────────────── Decorators ────────────────

def student_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") != "student" or not session.get("user_id"):
            flash("Student authentication required.", "warning")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated


def issuer_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("role") not in ("institute", "office") or not session.get("wallet_address"):
            flash("Approved issuer authorization required.", "danger")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated


# ──────────────── Landing & Auth Routes ────────────────

@app.route("/")
def index():
    if "user_id" in session:
        if session.get("role") == "student":
            return redirect(url_for("student_dashboard"))
        return redirect(url_for("issuer_dashboard"))
    return render_template("index.html")


@app.route("/signup", methods=["POST"])
def signup():
    """
    POST /signup:
    - Accepts role (student, institute, office).
    - If student: saves with status='active'.
    - If institute or office: saves with status='pending', wallet_address=None. Flashes approval note.
    """
    if not is_connected():
        flash("Database offline. Please try again later.", "danger")
        return redirect(url_for("index"))

    role = request.form.get("role", "").strip()
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "").strip()
    student_id = request.form.get("student_id", "").strip() or email

    if role not in ("student", "institute", "office"):
        flash("Invalid role selected.", "danger")
        return redirect(url_for("index"))

    pw_hash = hash_password(password)

    if role == "student":
        # Check duplicate
        if col_students().find_one({"$or": [{"email": email}, {"student_id": student_id}]}):
            flash("Student account with this email/ID already exists.", "warning")
            return redirect(url_for("index"))

        col_students().insert_one({
            "student_id": student_id,
            "name": name,
            "email": email,
            "password_hash": pw_hash,
            "status": "active",
            "created_at": datetime.now(),
        })
        flash("Student account registered successfully! You may now log in.", "success")
        return redirect(url_for("index"))

    # Institute or Office signup
    collection = col_institutes() if role == "institute" else col_offices()
    if collection.find_one({"email": email}):
        flash(f"{role.title()} with this email already registered.", "warning")
        return redirect(url_for("index"))

    collection.insert_one({
        "name": name,
        "email": email,
        "password_hash": pw_hash,
        "status": "pending",
        "wallet_address": None,
        "created_at": datetime.now(),
    })
    flash("Registration submitted! Awaiting Admin Approval before access is granted.", "info")
    return redirect(url_for("index"))


@app.route("/login", methods=["POST"])
def login():
    """
    POST /login:
    - Checks appropriate collection based on role.
    - If role is institute or office, verifies status:
        If 'pending': deny login.
        If 'approved': create session and store wallet_address in session.
    """
    if not is_connected():
        flash("Database offline.", "danger")
        return redirect(url_for("index"))

    role = request.form.get("role", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "").strip()

    if role == "student":
        user = col_students().find_one({"$or": [
            {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}},
            {"student_id": {"$regex": f"^{re.escape(email)}$", "$options": "i"}}
        ]})
    elif role == "institute":
        user = col_institutes().find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    elif role == "office":
        user = col_offices().find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    else:
        flash("Invalid role.", "danger")
        return redirect(url_for("index"))

    if not user:
        flash("Invalid email or password.", "danger")
        return redirect(url_for("index"))

    # Verify password (supports hashed and auto-migrates legacy plain text)
    stored_hash = user.get("password_hash")
    stored_plain = user.get("password")
    is_valid_pw = False
    if stored_hash and verify_password(password, stored_hash):
        is_valid_pw = True
    elif stored_plain and stored_plain == password:
        is_valid_pw = True
        # Transparently upgrade plain text to secure hash in DB
        user_col = col_students() if role == "student" else (col_institutes() if role == "institute" else col_offices())
        user_col.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(password)}, "$unset": {"password": ""}})

    if not is_valid_pw:
        flash("Invalid email or password.", "danger")
        return redirect(url_for("index"))

    # Check status for Institutes and Offices
    if role in ("institute", "office"):
        status = user.get("status", "pending")
        if status == "revoked":
            flash("Your organization account has been revoked by the Master Admin.", "danger")
            return redirect(url_for("index"))
        if status == "pending":
            flash("Account is awaiting admin approval. Please check back once Master Admin authorizes your organization.", "warning")
            return redirect(url_for("index"))
        if status != "approved":
            flash("Your registration was not approved. Contact the Master Admin.", "danger")
            return redirect(url_for("index"))

        # Setup approved issuer session
        session.permanent = True
        session["user_id"] = str(user["_id"])
        session["user_name"] = user.get("name")
        session["email"] = user.get("email")
        session["role"] = role
        session["wallet_address"] = user.get("wallet_address")
        flash(f"Welcome back, {user.get('name')}!", "success")
        return redirect(url_for("issuer_dashboard"))

    # Student session
    if role == "student":
        status = user.get("status", "active")
        if status == "revoked":
            flash("Your student account has been revoked by the Master Admin.", "danger")
            return redirect(url_for("index"))

    session.permanent = True
    session["user_id"] = str(user["_id"])
    session["student_id"] = user.get("student_id") or user.get("email")
    session["email"] = user.get("email")
    session["user_name"] = user.get("name")
    session["role"] = "student"
    flash(f"Welcome back, {user.get('name')}!", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))


# ──────────────── Student Operations ────────────────

@app.route("/student/dashboard", methods=["GET"])
@student_required
def student_dashboard():
    """
    GET /student/dashboard: Queries certificates matching the student's ID or Email (case-insensitive)
    and normalizes certificate properties so all records display properly.
    """
    student_id = session.get("student_id")
    student_email = session.get("email")

    # Fetch fresh student profile from DB
    student = None
    if is_connected() and session.get("user_id"):
        try:
            student = col_students().find_one({"_id": ObjectId(session["user_id"])})
        except Exception:
            pass

    # Gather all identifiers (Roll Number, Email, session values)
    identifiers = set()
    if student:
        if student.get("student_id"):
            identifiers.add(student["student_id"].strip())
        if student.get("email"):
            identifiers.add(student["email"].strip())
    if student_id:
        identifiers.add(str(student_id).strip())
    if student_email:
        identifiers.add(str(student_email).strip())

    certs = []
    if is_connected() and identifiers:
        or_clauses = []
        for ident in identifiers:
            escaped = re.escape(ident)
            or_clauses.append({"student_id": {"$regex": f"^{escaped}$", "$options": "i"}})
            or_clauses.append({"student_email": {"$regex": f"^{escaped}$", "$options": "i"}})
            or_clauses.append({"input_id": {"$regex": f"^{escaped}$", "$options": "i"}})
            or_clauses.append({"email": {"$regex": f"^{escaped}$", "$options": "i"}})

        certs = list(col_certificates().find({"$or": or_clauses}))

    # Normalize fields for template rendering
    for c in certs:
        if not c.get("hash") and c.get("cert_hash"):
            c["hash"] = c["cert_hash"]
        if not c.get("pdf_path") and c.get("cert_pdf"):
            c["pdf_path"] = c["cert_pdf"]
        if not c.get("qr_path") and c.get("qr_code"):
            c["qr_path"] = c["qr_code"]
        if not c.get("issuer_name"):
            c["issuer_name"] = "Authorized Issuer"
        if not c.get("issuer_type"):
            c["issuer_type"] = "Institute"
        if "visibility" not in c:
            c["visibility"] = "public"
        if "allowed_viewers" not in c:
            c["allowed_viewers"] = []

        cert_title = c.get("cert_title") or c.get("certificate_type")
        if not cert_title:
            itype = (c.get("issuer_type") or "").lower()
            dept = c.get("department") or ""
            exp = c.get("experience") or ""
            if itype == "office" or "company" in itype:
                if "intern" in exp.lower() or "intern" in dept.lower():
                    cert_title = f"Internship Certificate ({dept})" if dept else "Internship Certificate"
                elif exp:
                    cert_title = f"Experience Certificate ({dept})" if dept else "Experience Certificate"
                else:
                    cert_title = f"Corporate Certificate ({dept})" if dept else "Corporate Certificate"
            else:
                if "degree" in exp.lower() or "b.e" in exp.lower() or "b.tech" in exp.lower() or "bachelor" in exp.lower():
                    cert_title = f"Degree Certificate ({dept})" if dept else "Degree Certificate"
                elif dept and dept.lower() != "general":
                    cert_title = f"Degree Certificate ({dept})"
                else:
                    cert_title = "Academic Degree Certificate"
            c["cert_title"] = cert_title
            c["certificate_type"] = cert_title
            try:
                col_certificates().update_one({"_id": c["_id"]}, {"$set": {"cert_title": cert_title, "certificate_type": cert_title}})
            except Exception:
                pass
        else:
            c["cert_title"] = cert_title
            c["certificate_type"] = cert_title

    display_student_id = student.get("student_id") if student and student.get("student_id") else student_id
    display_email = student.get("email") if student and student.get("email") else student_email

    for idx, c in enumerate(certs):
        c["id_str"] = str(c.get("_id") or idx)
        # Category classification for filtering
        itype = (c.get("issuer_type") or "").lower()
        c["category"] = "academic" if itype == "institute" else ("corporate" if itype in ("office", "company") else "other")

    total_certs = len(certs)
    academic_count = sum(1 for c in certs if c.get("category") == "academic")
    office_count = sum(1 for c in certs if c.get("category") == "corporate")
    public_count = sum(1 for c in certs if c.get("visibility") != "private")
    private_count = sum(1 for c in certs if c.get("visibility") == "private")

    return render_template(
        "student_dashboard.html",
        student_id=display_student_id,
        user_name=session.get("user_name"),
        student_email=display_email,
        student=student,
        certs=certs,
        total_certs=total_certs,
        academic_count=academic_count,
        office_count=office_count,
        public_count=public_count,
        private_count=private_count,
    )


@app.route("/student/cert/privacy/<cert_hash>", methods=["POST"])
@student_required
def update_cert_privacy(cert_hash):
    """
    POST /student/cert/privacy/<cert_hash>:
    - Requires student session.
    - Accepts form data: visibility ('public' or 'private') and comma-separated allowed_emails.
    - Updates certificate document in MongoDB, splitting allowed_emails into allowed_viewers array.
    """
    if not is_connected():
        flash("Database offline.", "danger")
        return redirect(url_for("student_dashboard"))

    student_id = session.get("student_id")
    student_email = session.get("email")
    student = None
    if session.get("user_id"):
        try:
            student = col_students().find_one({"_id": ObjectId(session["user_id"])})
        except Exception:
            pass

    identifiers = set()
    if student:
        if student.get("student_id"):
            identifiers.add(student["student_id"].strip())
        if student.get("email"):
            identifiers.add(student["email"].strip())
    if student_id:
        identifiers.add(str(student_id).strip())
    if student_email:
        identifiers.add(str(student_email).strip())

    id_queries = []
    for ident in identifiers:
        escaped = re.escape(ident)
        id_queries.append({"student_id": {"$regex": f"^{escaped}$", "$options": "i"}})
        id_queries.append({"student_email": {"$regex": f"^{escaped}$", "$options": "i"}})
        id_queries.append({"input_id": {"$regex": f"^{escaped}$", "$options": "i"}})
        id_queries.append({"email": {"$regex": f"^{escaped}$", "$options": "i"}})

    cert = col_certificates().find_one({
        "$and": [
            {"$or": [{"hash": cert_hash}, {"cert_hash": cert_hash}]},
            {"$or": id_queries}
        ]
    })
    if not cert:
        flash("Certificate not found or unauthorized.", "danger")
        return redirect(url_for("student_dashboard"))

    visibility = request.form.get("visibility", "public").strip().lower()
    if visibility not in ("public", "private"):
        visibility = "public"

    allowed_emails_raw = request.form.get("allowed_emails", "")
    allowed_viewers = [
        e.strip().lower() for e in allowed_emails_raw.split(",") if e.strip()
    ]

    col_certificates().update_one(
        {"_id": cert["_id"]},
        {"$set": {
            "visibility": visibility,
            "allowed_viewers": allowed_viewers
        }}
    )

    flash(f"Certificate privacy updated to {visibility.title()} successfully! ({len(allowed_viewers)} organization(s) authorized)", "success")
    return redirect(url_for("student_dashboard"))


# ──────────────── Issuer Operations ────────────────

@app.route("/issuer/dashboard", methods=["GET"])
@issuer_required
def issuer_dashboard():
    """
    Issuer portal view displaying certificate issuance form and previously issued records.
    """
    issuer_name = session.get("user_name")
    certs = []
    registered_students = []
    if is_connected():
        certs = list(col_certificates().find({"issuer_name": issuer_name}).sort("created_at", -1))
        for idx, c in enumerate(certs):
            c["id_str"] = str(c.get("_id") or idx)
            if not c.get("cert_title"):
                itype = (c.get("issuer_type") or session.get("role") or "").lower()
                dept = c.get("department") or ""
                c["cert_title"] = f"{dept} Degree Certificate" if itype == "institute" else (f"{dept} Experience Certificate" if itype == "office" else "Verified Certificate")
        registered_students = list(col_students().find(
            {},
            {"_id": 0, "student_id": 1, "name": 1, "email": 1, "department": 1, "cgpa": 1}
        ).sort("name", 1))

    total_minted = len(certs)
    students_count = len(registered_students)

    return render_template(
        "issuer_dashboard.html",
        issuer_name=issuer_name,
        issuer_type=session.get("role"),
        wallet_address=session.get("wallet_address"),
        certs=certs,
        registered_students=registered_students,
        total_minted=total_minted,
        students_count=students_count,
    )


@app.route("/issue_certificate", methods=["POST"])
@issuer_required
def issue_certificate():
    """
    POST /issue_certificate:
    1. Validates that the recipient student exists in the database.
    2. Handles PDF upload.
    3. Generates SHA-256 hash.
    4. Signs issueCertificate on the blockchain using the logged-in entity's assigned wallet_address.
    5. Updates the certificates Mongo collection upon success.
    """
    if not is_connected():
        flash("Database offline.", "danger")
        return redirect(url_for("issuer_dashboard"))

    contract, w3 = get_contract()
    if not contract or not w3.is_connected():
        flash("Blockchain / Smart contract unavailable.", "danger")
        return redirect(url_for("issuer_dashboard"))

    student_input = request.form.get("student_id", "").strip()
    pdf_file = request.files.get("pdf_file")

    if not student_input or not pdf_file or pdf_file.filename == "":
        flash("Student ID and Certificate PDF are required.", "warning")
        return redirect(url_for("issuer_dashboard"))

    # Resolve student profile — student MUST exist in students collection
    student_doc = col_students().find_one({
        "$or": [
            {"student_id": {"$regex": f"^{re.escape(student_input)}$", "$options": "i"}},
            {"email": {"$regex": f"^{re.escape(student_input)}$", "$options": "i"}},
        ]
    })

    if not student_doc:
        flash(
            f"Issuance failed: Student '{student_input}' is not registered in the database. "
            "Institutes and offices can only issue certificates to students who exist in the database.",
            "danger"
        )
        return redirect(url_for("issuer_dashboard"))

    canonical_student_id = student_doc.get("student_id") or student_input
    student_email = student_doc.get("email") or (student_input if "@" in student_input else None)

    # Expanded metadata fields
    cert_title = request.form.get("cert_title", "").strip()
    recipient_name = request.form.get("recipient_name", "").strip() or (student_doc.get("name") if student_doc else "")
    department = request.form.get("department", "").strip() or (student_doc.get("department") if student_doc else "General")
    score = request.form.get("score", "").strip() or (student_doc.get("cgpa") if student_doc else "")
    experience = request.form.get("experience", "").strip()
    remarks = request.form.get("remarks", "").strip()

    if not cert_title:
        role = session.get("role")
        if role == "office":
            cert_title = f"{department} Experience Certificate" if department else "Experience Certificate"
        else:
            cert_title = f"{department} Degree Certificate" if department else "Degree Certificate"

    # 1. Save PDF file
    filename = secure_filename(f"{canonical_student_id}_{int(datetime.now().timestamp())}_{pdf_file.filename}")
    pdf_path = os.path.join(UPLOAD_FOLDER, filename)
    file_bytes = pdf_file.read()
    with open(pdf_path, "wb") as f:
        f.write(file_bytes)

    # 2. Compute Tamper-Proof SHA-256 hash across all metadata fields + PDF bytes
    cert_hash = generate_cert_hash(
        canonical_student_id,
        recipient_name,
        department,
        score,
        experience,
        remarks,
        file_bytes,
    )

    # 3. Generate QR code
    qr_filename = f"qr_{cert_hash[:16]}.png"
    qr_path = os.path.join(QR_FOLDER, qr_filename)
    make_qr_code(cert_hash, qr_path)

    # 4. Sign blockchain transaction using the issuer's assigned wallet
    issuer_wallet = session.get("wallet_address")
    clean_wallet = clean_eth_address(issuer_wallet, w3)

    try:
        tx_hash = contract.functions.issueCertificate(
            canonical_student_id,
            cert_hash
        ).transact({"from": clean_wallet})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        if receipt.status != 1:
            raise Exception("Blockchain transaction reverted.")
    except Exception as err:
        flash(f"Blockchain Issuance Error: {err}", "danger")
        return redirect(url_for("issuer_dashboard"))

    # 5. Save to MongoDB collection: certificates with expanded metadata
    col_certificates().insert_one({
        "student_id": canonical_student_id,
        "student_email": student_email,
        "input_id": student_input,
        "recipient_name": recipient_name,
        "name": recipient_name,
        "cert_title": cert_title,
        "certificate_type": cert_title,
        "department": department,
        "score": score,
        "experience": experience,
        "remarks": remarks,
        "hash": cert_hash,
        "cert_hash": cert_hash,
        "pdf_path": filename,
        "cert_pdf": filename,
        "qr_path": qr_filename,
        "qr_code": qr_filename,
        "issuer_name": session.get("user_name"),
        "issuer_type": session.get("role"),
        "tx_hash": receipt.transactionHash.hex(),
        "visibility": "public",
        "allowed_viewers": [],
        "created_at": datetime.now(),
    })

    flash("Certificate successfully issued and verified on Blockchain!", "success")
    return redirect(url_for("issuer_dashboard"))


# ──────────────── Public Verification (Off-Chain Privacy Gatekeeper) ────────────────

@app.route("/verify", methods=["GET", "POST"])
def verify():
    """
    Public verification endpoint with Off-Chain Privacy Gatekeeper:
    1. Query MongoDB for submitted hash. If not found, return 'Invalid Hash'.
    2. Check visibility ('public' vs 'private').
    3. If 'public', proceed to Web3 verification.
    4. If 'private', check for active Institute or Office session.
    5. If logged-in organization's email is in allowed_viewers, proceed to Web3 query.
    6. If not logged in or email not authorized, immediately return secure denial without calling blockchain.
    """
    result = None
    if request.method == "POST":
        cert_hash = request.form.get("cert_hash", "").strip()

        # Fallback to uploaded QR image decoding
        if "qr_file" in request.files and request.files["qr_file"].filename != "":
            try:
                from PIL import Image
                from pyzbar.pyzbar import decode
                img = Image.open(request.files["qr_file"])
                decoded = decode(img)
                if decoded:
                    cert_hash = decoded[0].data.decode("utf-8").strip()
            except Exception as e:
                print(f"[!] Server QR decode note: {e}")

        if not cert_hash:
            result = {"status": "INVALID", "message": "No certificate hash provided."}
            return render_template("verify.html", result=result)

        # ── OFF-CHAIN PRIVACY GATEKEEPER ──
        if not is_connected():
            result = {"status": "INVALID", "message": "Verification database is currently offline."}
            return render_template("verify.html", result=result)

        # Step 1: Query MongoDB for the submitted hash. If it doesn't exist, return 'Invalid Hash'.
        cert_doc = col_certificates().find_one({"hash": cert_hash})
        if not cert_doc:
            result = {"status": "INVALID", "message": "Invalid Hash"}
            return render_template("verify.html", result=result)

        # Step 2: Check the visibility field
        visibility = cert_doc.get("visibility", "public").strip().lower()

        # Step 3, 4, 5, 6: Authorization check for private certificates
        if visibility == "private":
            active_role = session.get("role")
            user_email = (session.get("email") or "").strip().lower()
            allowed_viewers = [v.strip().lower() for v in cert_doc.get("allowed_viewers", []) if v]

            # Allowed only if active session is Institute or Office AND email is in allowed_viewers
            if active_role not in ("institute", "office") or not user_email or user_email not in allowed_viewers:
                # Step 6: Immediate secure denial without querying blockchain
                result = {
                    "status": "INVALID",
                    "message": "Certificate not found or is set to Private."
                }
                return render_template("verify.html", result=result)

        # Proceed to query CertificateRegistry.verifyCertificate() via Web3.py
        contract, w3 = get_contract()
        if not contract or not w3.is_connected():
            result = {"status": "INVALID", "message": "Blockchain network is currently unavailable."}
            return render_template("verify.html", result=result)

        try:
            is_valid, student_id, issuer, timestamp = contract.functions.verifyCertificate(cert_hash).call()

            if is_valid:
                v_title = cert_doc.get("cert_title") or cert_doc.get("certificate_type")
                if not v_title:
                    v_type = (cert_doc.get("issuer_type") or "").lower()
                    v_dept = cert_doc.get("department") or ""
                    v_title = f"{v_dept} Degree Certificate" if v_type == "institute" else (f"{v_dept} Experience Certificate" if v_type == "office" else "Verified Certificate")

                result = {
                    "status": "VALID",
                    "student_id": student_id,
                    "recipient_name": cert_doc.get("recipient_name") or cert_doc.get("name") or "N/A",
                    "cert_title": v_title,
                    "department": cert_doc.get("department") or "N/A",
                    "score": cert_doc.get("score") or cert_doc.get("cgpa") or "N/A",
                    "experience": cert_doc.get("experience") or "N/A",
                    "remarks": cert_doc.get("remarks") or "N/A",
                    "issuer_address": issuer,
                    "issuer_name": cert_doc.get("issuer_name", "Authorized Issuer"),
                    "issuer_type": cert_doc.get("issuer_type", "N/A"),
                    "cert_pdf": cert_doc.get("pdf_path"),
                    "pdf_path": cert_doc.get("pdf_path"),
                    "visibility": visibility.title(),
                    "issue_date": datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S") if timestamp else "N/A",
                    "timestamp": datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S") if timestamp else "N/A",
                }
            else:
                result = {"status": "INVALID", "message": "Certificate hash is not registered on the Blockchain."}
        except Exception as err:
            result = {"status": "INVALID", "message": f"Verification error: {err}"}

    return render_template("verify.html", result=result)


if __name__ == "__main__":
    port = int(os.getenv("CLIENT_PORT", 5001))
    app.run(debug=True, port=port)
