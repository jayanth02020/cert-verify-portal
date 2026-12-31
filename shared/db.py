"""
shared/db.py — Centralized PyMongo Database Connector & Collection Accessors.
"""
import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

_client = None
_db = None
_connected = False


def get_db():
    """Lazy-connect to MongoDB and return (db_instance, is_connected_bool)."""
    global _client, _db, _connected
    if _client is not None:
        return _db, _connected
    try:
        uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/cert_verify_db")
        _client = MongoClient(uri, serverSelectionTimeoutMS=2500)
        _client.server_info()  # ping server
        _db = _client["cert_verify_db"]
        _connected = True
    except Exception as e:
        print(f"[!] MongoDB Connection Warning: {e}")
        _connected = False
        _db = None
    return _db, _connected


def is_connected():
    _, ok = get_db()
    return ok


# ──────────────── Collections ────────────────

def col_students():
    """Schema: {_id, name, email, password_hash, status: 'active'}"""
    db, ok = get_db()
    return db["students"] if ok else None


def col_institutes():
    """Schema: {_id, name, email, password_hash, status: 'pending'|'approved', wallet_address: null|'0x...'}"""
    db, ok = get_db()
    return db["institutes"] if ok else None


def col_offices():
    """Schema: {_id, name, email, password_hash, status: 'pending'|'approved', wallet_address: null|'0x...'}"""
    db, ok = get_db()
    return db["offices"] if ok else None


def col_certificates():
    """Schema: {_id, student_id, student_email, recipient_name, department, score, experience, remarks, hash, pdf_path, qr_path, issuer_name, issuer_type, visibility, allowed_viewers, tx_hash, created_at}"""
    db, ok = get_db()
    return db["certificates"] if ok else None
