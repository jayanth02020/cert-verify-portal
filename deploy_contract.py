"""
deploy_contract.py — Compiles and deploys CertificateRegistry.sol to Ganache.
"""
import os
import json
from solcx import compile_standard, install_solc
from web3 import Web3
from dotenv import load_dotenv

load_dotenv()

GANACHE_URL = os.getenv("GANACHE_URL", "http://127.0.0.1:7545")
w3 = Web3(Web3.HTTPProvider(GANACHE_URL))

if not w3.is_connected():
    raise ConnectionError(f"Could not connect to Ganache RPC at {GANACHE_URL}")

install_solc("0.8.0")

contract_path = os.path.join("contract", "CertificateRegistry.sol")
with open(contract_path, "r", encoding="utf-8") as f:
    source_code = f.read()

compiled_sol = compile_standard(
    {
        "language": "Solidity",
        "sources": {"CertificateRegistry.sol": {"content": source_code}},
        "settings": {
            "outputSelection": {
                "*": {"*": ["abi", "metadata", "evm.bytecode", "evm.sourceMap"]}
            }
        },
    },
    solc_version="0.8.0",
)

bytecode = compiled_sol["contracts"]["CertificateRegistry.sol"]["CertificateRegistry"]["evm"]["bytecode"]["object"]
abi = compiled_sol["contracts"]["CertificateRegistry.sol"]["CertificateRegistry"]["abi"]

# Save ABI file
abi_file_path = os.path.join("contract", "CertificateRegistry_abi.json")
with open(abi_file_path, "w", encoding="utf-8") as f:
    json.dump(abi, f, indent=4)

# Master Admin is deployer (accounts[0])
master_admin = w3.eth.accounts[0]
contract_factory = w3.eth.contract(abi=abi, bytecode=bytecode)

print(f"Deploying CertificateRegistry from MasterAdmin ({master_admin})...")
tx_hash = contract_factory.constructor().transact({"from": master_admin})
receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

print("=" * 60)
print("Contract Deployed Successfully!")
print(f"Contract Address : {receipt.contractAddress}")
print(f"Master Admin     : {master_admin}")
print("=" * 60)
print(f"Paste this address into your .env as CONTRACT_ADDRESS={receipt.contractAddress}")
