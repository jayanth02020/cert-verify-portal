"""
shared/utils.py — Cryptographic Hashing and QR Code Generation.
"""
import os
import hashlib
import qrcode


def generate_cert_hash(
    student_id: str,
    recipient_name: str,
    department: str,
    score: str,
    experience: str,
    remarks: str,
    file_bytes: bytes,
) -> str:
    """
    Computes a tamper-proof SHA-256 hash combining:
    student_id + recipient_name + department + score + experience + remarks + pdf_bytes.
    """
    metadata = (
        str(student_id or "").strip()
        + str(recipient_name or "").strip()
        + str(department or "").strip()
        + str(score or "").strip()
        + str(experience or "").strip()
        + str(remarks or "").strip()
    )
    hasher = hashlib.sha256()
    hasher.update(metadata.encode("utf-8"))
    hasher.update(file_bytes)
    return hasher.hexdigest()


def make_qr_code(cert_hash: str, output_path: str):
    """
    Generates a QR code image holding the certificate hash and saves to disk.
    """
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(cert_hash)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    img.save(output_path)
