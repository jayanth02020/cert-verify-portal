"""
shared/web3_client.py — Web3.py RPC Connector and Contract Loader.
"""
import os
import json
import re
from web3 import Web3
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
ABI_PATH = os.path.join(PROJECT_ROOT, "contract", "CertificateRegistry_abi.json")

_w3 = None
_contract = None


def get_w3():
    """Return a cached or initialized Web3 instance."""
    global _w3
    if _w3 is not None:
        return _w3
    _w3 = Web3(
        Web3.HTTPProvider(
            os.getenv("GANACHE_URL", "http://127.0.0.1:7545"),
            request_kwargs={"timeout": 5},
        )
    )
    return _w3


def clean_eth_address(raw_address: str, w3=None):
    """Sanitizes raw address string into an EIP-55 checksummed Ethereum address."""
    if not raw_address:
        return None
    match = re.search(r"0x[a-fA-F0-9]{40}", raw_address.strip())
    if not match:
        return None
    addr = match.group(0)
    w = w3 or get_w3()
    try:
        return w.to_checksum_address(addr)
    except Exception:
        return addr


def get_contract():
    """Returns (contract_instance, w3) or (None, w3)."""
    global _contract
    w3 = get_w3()
    if _contract is not None:
        return _contract, w3

    contract_address = os.getenv("CONTRACT_ADDRESS", "").strip()
    if not os.path.exists(ABI_PATH) or not contract_address or not w3.is_connected():
        return None, w3

    try:
        clean_addr = clean_eth_address(contract_address, w3)
        with open(ABI_PATH, "r") as f:
            abi = json.load(f)
        _contract = w3.eth.contract(address=clean_addr, abi=abi)
        return _contract, w3
    except Exception as e:
        print(f"[!] Contract load error: {e}")
        return None, w3
