# CertChain Project Documentation & Technical Analysis

**Evidence Labels:**
- `[STATED]`: Directly verified in repository source code, configuration files, or prior recorded project instructions.
- `[INFERRED]`: Deductions derived from architectural patterns, schema definitions, or implementation mechanics (with rationale explicitly stated).
- `[NOT DECIDED]`: Information that is neither specified in the code nor present in the conversation history.

---

## 1. PROJECT SNAPSHOT

- **Project Title (as assigned):** `[NOT DECIDED]` The provided parameter was the placeholder `[PASTE YOUR TITLE HERE]`.
- **Counterpart Project Title:** `[NOT DECIDED]` The provided parameter was the placeholder `[PASTE THE OTHER TITLE HERE]`.
- **System Names in Codebase & UI:** `[STATED]` "CertChain", "CertChain Portal", and "CertChain — Decoupled RBAC Microservices Architecture".
- **One-Paragraph Plain-Language Summary:** `[INFERRED]` CertChain is a decentralized academic and corporate credential management platform that decouples governance administration from operational issuance and verification. Built with an Ethereum smart contract and two physically separated Python Flask microservices backed by MongoDB, the system enables accredited institutions and corporate employers to issue tamper-proof certificates cryptographically bound by multi-field SHA-256 digests. It incorporates an on-chain Role-Based Access Control (RBAC) governance framework alongside an off-chain privacy gatekeeper that empowers students to restrict public verification access exclusively to authorized organization whitelists.
- **Problem Being Solved:** `[STATED]` Widespread academic credential fraud, paper and digital certificate forgery, cumbersome and slow manual background verification processes by employers, and privacy violations where students lose sovereignty over who can inspect their academic records.
- **Target Users:** `[STATED]` 
  1. *Master Admin:* Institutional governance authority supervising accreditation and blockchain issuer authorization.
  2. *Accredited Issuers:* Universities, academic institutes, and corporate office HR departments issuing verified credentials.
  3. *Students / Recipients:* Students and candidates holding digital credentials, inspecting certificates, and configuring privacy whitelists.
  4. *Public Verifiers / Employers:* Third-party recruiters, background checkers, and institutions validating certificate authenticity.
- **Exact Stated Presentation Objectives:** `[STATED]`
  1. Decouple the monolithic portal into two independent services (Admin Governance on Port 5000 and Client Operations on Port 5001).
  2. Eliminate hardcoded credentials using cryptographic password hashing (`werkzeug.security`).
  3. Implement on-chain Role-Based Access Control (RBAC) in Solidity (`masterAdmin` vs `authorizedIssuers`).
  4. Build an Off-Chain Privacy Gatekeeper in MongoDB allowing students to set visibility to `"public"` or `"private"` with an `allowed_viewers` email whitelist.
  5. Expand certificate metadata to include recipient name, department, score/grade, experience, and remarks, combining all fields and raw PDF bytes into a single tamper-proof SHA-256 digest.
  6. Implement an on-chain issuer approval and account revocation lifecycle (`addIssuer` and `removeIssuer`).
  7. Provide multi-modal verification (manual hash lookup, QR image upload, and real-time live optical camera scanning).

---

## 2. SCOPE

- **In Scope:** `[STATED]`
  - Smart Contract RBAC (`contract/CertificateRegistry.sol`) with `masterAdmin`, `authorizedIssuers` mapping, `addIssuer`, `removeIssuer`, `issueCertificate`, and `verifyCertificate`.
  - Service A: Master Admin Governance Portal (`admin_portal/app.py` running on Port 5000) managing registration requests and ledger accreditation.
  - Service B: Client Operations Portal (`client_portal/app.py` running on Port 5001) handling user onboarding, credential issuance, student portals, and verification.
  - Dual-service runner orchestration script (`run.py`).
  - PyMongo multi-collection database architecture in MongoDB (`students`, `institutes`, `offices`, `certificates`).
  - Off-Chain Privacy Gatekeeper preventing unauthorized verification queries from hitting the blockchain when a certificate is marked private.
  - Multi-field deterministic SHA-256 hash generation binding metadata and uploaded PDF file bytes.
  - QR Code generation (`qrcode` library) and QR scanning (`html5-qrcode` browser scanner + fallback backend `pyzbar`).
  - Unified design system (`static/styles.css`, `static/interactions.js`, `static/logo.png`) featuring dark obsidian glassmorphism, scroll progress tracking, card spotlights, and smooth page transitions.
- **Explicitly Out of Scope:** `[STATED]`
  - PDF document generation from scratch (Institutes upload existing official PDF award documents; the system hashes and verifies them).
  - Production Ethereum mainnet gas payments (Local Ganache testnet is used for local cost-free development).
  - External wallet extensions such as MetaMask or browser Web3 injection (Transactions are executed server-side via Web3.py using pre-allocated Ganache accounts).
  - Decentralized file storage networks (IPFS, Arweave, Filecoin); files are stored on the local application server filesystem under `static/uploads/` and `static/qrcodes/`.
- **Assumptions About Counterpart Project & External Systems:** `[INFERRED]`
  - It is assumed the counterpart project also deals with blockchain certificate verification. The key areas of divergence identified in CertChain are: physical microservices decoupling (governance separated from operations), dual-layer RBAC (on-chain issuer authorization + on-chain revocation), off-chain student privacy whitelisting, and multi-field byte concatenation hashing.
  - External systems: Requires a running local MongoDB instance on port 27017 and a local Ethereum JSON-RPC provider (Ganache) on port 7545.

---

## 3. ACTORS AND USER FLOWS

### 1. Master Admin (Governance Authority)
- **Role & Capabilities:** `[STATED]` Has root supervisory control on Port 5000. Inspects pending accreditation requests from Institutes and Offices, assigns dedicated Ethereum wallet addresses, executes smart contract authorization (`addIssuer`), monitors the global directory of registered accounts, and revokes organizations (`removeIssuer`) on-chain.
- **Authentication:** `[STATED]` Navigates to `http://localhost:5000/admin/login`. Submits username and passphrase matching environment variables `ADMIN_USER` and `ADMIN_PASSWORD` (defaults: `masteradmin` / `Admin@2026`). Session flag `session["is_master_admin"] = True` is established via `@admin_required` decorator.
- **Workflow:**
  1. Logs in at `/admin/login` → Redirected to `/admin/requests`.
  2. Views table of pending Institutes and Offices (`status == "pending"`).
  3. Selects an unused Ganache wallet address (from datalist `w3.eth.accounts[1:]`).
  4. Submits approval form (`POST /admin/approve/<role>/<user_id>`).
  5. Web3 calls `CertificateRegistry.addIssuer(wallet_address)` signed by `w3.eth.accounts[0]`.
  6. Upon transaction confirmation (`receipt.status == 1`), MongoDB document is updated to `status: "approved"` with `wallet_address`.
  7. Navigates to `/admin/accounts` to review the global directory.
  8. Can click `"🚫 Revoke On-Chain"` (`POST /admin/revoke/<role>/<user_id>`), which calls `removeIssuer(wallet_address)` on-chain and marks the entity `status: "revoked"` in MongoDB.

### 2. Accredited Issuers (Institutes & Corporate Offices)
- **Role & Capabilities:** `[STATED]` Academic universities, colleges, and company HR offices operating on Port 5001. Once approved by the Master Admin, issuers log in to mint new certificates on-chain using their assigned Ethereum wallet.
- **Authentication:** `[STATED]` Registers via `/signup` with role `"institute"` or `"office"`. Initial state is `status: "pending"`, `wallet_address: None`. Attempting to log in before approval returns a warning flash. Once approved, signs in at `/login` with email and password verified via `werkzeug.security.check_password_hash`. Session variables stored: `user_id`, `user_name`, `email`, `role`, `wallet_address`.
- **Workflow:**
  1. Submits registration at `/signup` with organization name, email, and password.
  2. Waits for Master Admin approval on Port 5000.
  3. Logs in at `/login` → Redirected to `/issuer/dashboard`.
  4. Enters recipient metadata: `student_id`, `recipient_name`, `department`, `score`, `experience`, `remarks`, and uploads the official `pdf_file`.
  5. Submits form (`POST /issue_certificate`).
  6. Backend writes PDF to `static/uploads/`, hashes metadata + file bytes into a SHA-256 digest, generates a QR code PNG, and executes `issueCertificate(studentId, hash)` on the smart contract from the issuer's assigned wallet.
  7. On receipt confirmation, writes the certificate record to MongoDB.
  8. Issuer views history table of all certificates issued by their organization.

### 3. Students (Certificate Recipients)
- **Role & Capabilities:** `[STATED]` Certificate recipients operating on Port 5001. Can sign up, log in, view all certificates issued to their Roll Number or Email, download original PDF documents and QR codes, and configure individual certificate privacy settings.
- **Authentication:** `[STATED]` Signs up via `/signup` with `role: "student"`, providing `student_id`, `name`, `email`, and `password`. Account is immediately `status: "active"`. Logs in at `/login` using student ID or email with hashed password verification. Session variables stored: `user_id`, `student_id`, `email`, `user_name`, `role: "student"`.
- **Workflow:**
  1. Signs up at `/signup` and logs in at `/login` → Redirected to `/student/dashboard`.
  2. Dashboard queries MongoDB `certificates` matching the student's ID or Email (case-insensitive regex).
  3. Student views cards for all earned credentials with metadata, issuer name, issue timestamp, original PDF download link, and QR verification graphic.
  4. **Privacy Whitelist Configuration:** Student clicks "Privacy & Access Whitelist" on any certificate card.
  5. Selects visibility: `"public"` (anyone can verify) or `"private"` (restricted).
  6. If private, enters comma-separated list of authorized organizational emails (e.g., `hr@google.com, admissions@stanford.edu`).
  7. Submits `POST /student/cert/privacy/<cert_hash>`. Backend splits and stores emails in `allowed_viewers` array in MongoDB.

### 4. Public Verifiers & Prospective Employers
- **Role & Capabilities:** `[STATED]` Recruiters, employers, and background checkers verifying credential claims on Port 5001. Can verify credentials anonymously if public, or log in as an authorized organization to inspect private records.
- **Authentication:** `[STATED]` Public access requires no authentication for `"public"` certificates. If a certificate is set to `"private"`, the verifier must have an active logged-in session as an Institute or Office whose email is listed in the certificate's `allowed_viewers` whitelist.
- **Workflow:**
  1. Navigates to `http://localhost:5001/verify`.
  2. Selects verification input mode:
     - *Option A:* Manually enters SHA-256 hash.
     - *Option B:* Uploads QR code image file (scanned in-browser by `html5-qrcode` or on backend via `pyzbar`).
     - *Option C:* Scans physical/digital QR code live using webcam via `Html5QrcodeScanner`.
  3. Submits `POST /verify`.
  4. **Off-Chain Privacy Gatekeeper Interception:**
     - Checks if hash exists in MongoDB. If missing → returns `"Invalid Hash"`.
     - Checks `visibility`. If `"private"`, verifies whether current user is logged in as an Institute/Office and their email is in `allowed_viewers`. If unauthorized → immediately displays `"Certificate not found or is set to Private"` without contacting the blockchain.
  5. If authorized or public, queries smart contract `verifyCertificate(hash)` via Web3.py.
  6. Displays validated metadata, issuer address, issuance timestamp, and links to the original PDF and student profile.

---

## 4. SYSTEM ARCHITECTURE

```mermaid
flowchart TD
    subgraph ServiceA ["Service A: Admin Governance (Port 5000)"]
        A_UI["Admin Governance Dashboard<br/>(login.html, requests.html, accounts.html)"]
        A_App["admin_portal/app.py<br/>Flask Server"]
    end

    subgraph ServiceB ["Service B: Client Operations (Port 5001)"]
        B_UI["Client Operations UI<br/>(index.html, issuer_dashboard.html, student_dashboard.html, verify.html)"]
        B_App["client_portal/app.py<br/>Flask Server"]
        B_Gatekeeper["Off-Chain Privacy Gatekeeper<br/>(/verify route logic)"]
    end

    subgraph SharedModules ["Shared Core Layer"]
        DB["shared/db.py<br/>(PyMongo Connector)"]
        W3C["shared/web3_client.py<br/>(Web3.py RPC + EIP-55 Sanitizer)"]
        AUTH["shared/auth.py<br/>(werkzeug.security)"]
        UTILS["shared/utils.py<br/>(SHA-256 Hasher + QRCode)"]
    end

    subgraph StorageLayer ["Persistence & Ledger"]
        MONGO[("MongoDB (cert_verify_db)<br/>Collections: students, institutes,<br/>offices, certificates")]
        FS[("Local Filesystem<br/>static/uploads/ (PDFs)<br/>static/qrcodes/ (QRs)")]
        EVM[("Ganache EVM (Port 7545)<br/>Smart Contract:<br/>CertificateRegistry.sol")]
    end

    A_UI <--> A_App
    B_UI <--> B_App
    B_App --> B_Gatekeeper

    A_App --> SharedModules
    B_App --> SharedModules

    SharedModules --> MONGO
    SharedModules --> FS
    SharedModules --> EVM
```

### End-to-End Operation Data Flows

#### Flow 1: Issuer Accreditation & Key Assignment
1. Organization registers on Port 5001 (`POST /signup`) → document inserted into `institutes` or `offices` collection with `status: "pending"`.
2. Master Admin visits Port 5000 (`GET /admin/requests`) → app queries pending records and fetches available Ganache accounts `w3.eth.accounts[1:]`.
3. Admin selects an account (e.g., `0x6c65...`) and clicks Approve (`POST /admin/approve/<role>/<user_id>`).
4. Web3.py calls `CertificateRegistry.addIssuer(0x6c65...)` signed by Master Admin (`w3.eth.accounts[0]`).
5. Transaction executes on Ganache EVM → emits `IssuerAdded` event → receipt returned (`status: 1`).
6. MongoDB document updated with `status: "approved"` and `wallet_address: "0x6c65..."`.

#### Flow 2: Multi-Field Tamper-Proof Credential Issuance
1. Approved issuer logs into Port 5001 → submits form at `POST /issue_certificate`.
2. Backend saves PDF file to `static/uploads/<student_id>_<timestamp>_<filename>.pdf`.
3. Calls `generate_cert_hash(student_id, recipient_name, department, score, experience, remarks, file_bytes)`: computes SHA-256 digest over concatenated string + file binary stream.
4. Calls `make_qr_code(cert_hash, "static/qrcodes/qr_<hash[:16]>.png")`.
5. Web3.py connects to Ganache and calls `CertificateRegistry.issueCertificate(student_id, cert_hash)` signed by `session["wallet_address"]`.
6. Ganache verifies `authorizedIssuers[msg.sender] == true` and `!certificates[hash].exists` → records struct on-chain → emits `CertificateIssued`.
7. Backend receives transaction receipt → inserts full document into MongoDB `certificates` collection.

#### Flow 3: Off-Chain Privacy Gatekeeper Verification
```mermaid
sequenceDiagram
    autonumber
    actor V as Verifier / Employer
    participant S as Service B (/verify)
    participant M as MongoDB (certificates)
    participant B as Ganache Smart Contract

    V->>S: POST /verify (cert_hash or QR scan)
    S->>M: Query document by hash
    alt Hash not found in DB
        M-->>S: null
        S-->>V: Return "Invalid Hash"
    else Hash found in DB
        M-->>S: Return cert_doc (visibility, allowed_viewers)
        alt Visibility == "private"
            S->>S: Check session role (must be institute/office)
            S->>S: Check session email in allowed_viewers array
            alt Not logged in OR email not in whitelist
                S-->>V: Return "Certificate not found or is set to Private" (Blockchain NOT called)
            end
        end
        S->>B: verifyCertificate(cert_hash).call()
        B-->>S: returns (isValid, studentId, issuerAddress, timestamp)
        alt isValid == true
            S-->>V: Render "GENUINE RECORD" with verified metadata & PDF download
        else isValid == false
            S-->>V: Render "INVALID / FORGERY"
        end
    end
```

---

## 5. BLOCKCHAIN LAYER

### Platform, Network, Consensus, and Cost
- **Platform:** `[STATED]` Ethereum Virtual Machine (EVM) compatible smart contracts written in Solidity.
- **Network:** `[STATED]` Local development private testnet powered by Ganache (RPC URL: `http://127.0.0.1:7545`, default port 7545).
- **Network ID & Parameters:** `[STATED]` Ganache network ID `5777`, Gas Limit `6,721,975`, Gas Price `20,000,000,000 wei` (20 Gwei).
- **Production Chain Rationale:** `[INFERRED]` Ganache was chosen for zero-cost rapid prototyping, deterministic account balances (10 accounts pre-funded with 100 ETH each), and instant block mining without testnet faucet delays. Deployment to public EVM testnets (Sepolia, Polygon Amoy) requires only updating `GANACHE_URL` and adding private key transaction signing.
- **Consensus Assumptions:** `[INFERRED]` Ganache uses instant auto-mining (proof-of-authority mock). No real consensus fork risks or finality delays exist in the local environment.
- **Gas / Cost Considerations:** `[STATED]` In local development, gas fees are nominal and deducted from pre-allocated test accounts. Real-world deployment on Ethereum mainnet would incur high gas fees for `issueCertificate`; Layer 2 solutions (Polygon, Arbitrum) would be required to maintain low transaction costs.
- **Wallet / Provider Library:** `[STATED]` Python `web3` version `6.20.0` utilizing `Web3.HTTPProvider(request_kwargs={"timeout": 5})`. Sanitization uses custom `clean_eth_address()` with regex and EIP-55 checksum conversion (`w3.to_checksum_address`).
- **Transaction Signing Model:** `[STATED]` Custodial / Node-managed. Transactions pass `{"from": address}` directly to Ganache's unlocked account pool. No private keys are stored in code or handled in the browser.

### Active Smart Contract Specification: `contract/CertificateRegistry.sol`
- **Compiler Pragma:** `[STATED]` `pragma solidity ^0.8.0;`
- **Compiled Version:** `[STATED]` solc `0.8.0` via `py-solc-x` `2.0.2`.
- **Contract Name:** `[STATED]` `CertificateRegistry`

#### State Variables
| Name | Type | Access | Description |
|---|---|---|---|
| `masterAdmin` | `address` | `public` | Root administrator address initialized in constructor to deployer (`msg.sender`). |
| `authorizedIssuers` | `mapping(address => bool)` | `public` | Boolean mapping indicating whether an Ethereum address is accredited to issue certificates. |
| `certificates` | `mapping(string => Certificate)` | `public` | Maps SHA-256 certificate hash strings to on-chain `Certificate` structs. |

#### Structs
```solidity
struct Certificate {
    string studentId;
    string hash;
    address issuer;
    uint256 timestamp;
    bool exists;
}
```

#### Modifiers
- `onlyMasterAdmin()`: `[STATED]` `require(msg.sender == masterAdmin, "Access denied: MasterAdmin only");`
- `onlyAuthorizedIssuer()`: `[STATED]` `require(authorizedIssuers[msg.sender], "Access denied: Unauthorized issuer");`

#### Events
- `event IssuerAdded(address indexed issuer, uint256 timestamp);` `[STATED]`
- `event IssuerRemoved(address indexed issuer, uint256 timestamp);` `[STATED]`
- `event CertificateIssued(string indexed hash, string studentId, address indexed issuer, uint256 timestamp);` `[STATED]`

#### Functions
1. `constructor()`: `[STATED]` Sets `masterAdmin = msg.sender`.
2. `addIssuer(address _issuer) external onlyMasterAdmin`: `[STATED]` Validates `_issuer != address(0)` and not already authorized; sets `authorizedIssuers[_issuer] = true`; emits `IssuerAdded`.
3. `removeIssuer(address _issuer) public onlyMasterAdmin`: `[STATED]` Revokes issuer access; sets `authorizedIssuers[_issuer] = false`; emits `IssuerRemoved`.
4. `issueCertificate(string memory _studentId, string memory _hash) external onlyAuthorizedIssuer`: `[STATED]` Reverts if `certificates[_hash].exists == true` with `"Certificate hash already registered on-chain"`; stores `Certificate` struct with `msg.sender` as issuer, `block.timestamp`, and `exists: true`; emits `CertificateIssued`.
5. `verifyCertificate(string memory _hash) external view returns (bool isValid, string memory studentId, address issuer, uint256 timestamp)`: `[STATED]` Public read query returning `(cert.exists, cert.studentId, cert.issuer, cert.timestamp)`.

### On-Chain vs. Off-Chain Data Placement Rationale
- **Stored On-Chain:** `[STATED]` `studentId`, `hash` (SHA-256 digest), `issuer` (wallet address), `timestamp` (block timestamp), `exists` (boolean), and issuer authorization booleans.
- **Stored Off-Chain in MongoDB:** `[STATED]` Full student names, recipient emails, department specialization, numeric scores / GPA, experience duration, qualitative remarks, file storage paths, transaction hash strings, privacy visibility flags (`"public"` / `"private"`), and email whitelist arrays (`allowed_viewers`).
- **Stored Off-Chain on Filesystem:** `[STATED]` Original PDF document byte streams (`static/uploads/`) and generated QR code image PNGs (`static/qrcodes/`).
- **Architectural Rationale:** `[INFERRED]`
  1. *Gas Minimization:* Storing binary PDF files or lengthy text strings on Ethereum is cost-prohibitive. Hashing content reduces any document to an immutable 32-byte (64 hex-character) fingerprint.
  2. *Data Privacy & GDPR Right-to-be-Forgotten:* Blockchain records are permanent and globally visible. Placing student academic scores and PII (Personally Identifiable Information) directly on-chain violates privacy mandates. Keeping PII off-chain in MongoDB allows privacy gating while maintaining verifiable cryptographic proof on-chain.

### Deployment Script & Current Address
- **Script:** `[STATED]` `deploy_contract.py`
- **Compiler Integration:** Uses `solcx.compile_standard` to compile `contract/CertificateRegistry.sol`, extracts EVM bytecode and ABI, writes `contract/CertificateRegistry_abi.json`, and deploys via `w3.eth.contract(...).constructor().transact({"from": master_admin})`.
- **Deployer Account:** `[STATED]` `w3.eth.accounts[0]`.
- **Current Deployed Address in `.env`:** `[STATED]` `CONTRACT_ADDRESS=0x8d84038E52b4a03B5934c8a918C0916d2fD1bb1D`.

---

## 6. CERTIFICATE GENERATION

- **PDF Generation Library:** `[STATED]` No automated PDF layout library (such as ReportLab or WeasyPrint) is used. The issuer uploads an existing official certificate PDF.
- **Input Fields Accepted:** `[STATED]`
  1. `student_id` (Text, required): Student Roll Number, College ID, or Email.
  2. `recipient_name` (Text, required): Full legal name of the recipient.
  3. `department` (Text, required): Department or academic branch (e.g., Computer Science).
  4. `score` (Text, required): GPA, percentage, or award honors (e.g., "9.4 CGPA").
  5. `experience` (Text, optional): Duration or internship period (e.g., "6 Months").
  6. `remarks` (Text, optional): Feedback or accolades (e.g., "First Class with Distinction").
  7. `pdf_file` (File, application/pdf, required): Binary certificate document.
- **Tamper-Proof Hashing Algorithm:** `[STATED]` SHA-256 (`hashlib.sha256()`).
- **Exact Hashing Construction (`shared/utils.py`):** `[STATED]`
  $$\text{Metadata} = \text{student\_id} + \text{recipient\_name} + \text{department} + \text{score} + \text{experience} + \text{remarks}$$
  $$\text{Hash} = \text{SHA-256}(\text{Metadata}.\text{encode}(\text{'utf-8'}) + \text{file\_bytes})$$
  *Significance:* If a malicious party alters even a single character of the student's name, score, or remarks, or alters a single pixel or text byte inside the PDF, the recomputed SHA-256 hash completely diverges from the blockchain record.
- **QR Code Generation:** `[STATED]` Uses Python `qrcode` library:
  - Configuration: `version=1`, `box_size=10`, `border=4`, black foreground on white background.
  - Payload: Exact 64-character SHA-256 hex string.
  - File Naming: `static/qrcodes/qr_<cert_hash[:16]>.png`.
- **Storage Locations:** `[STATED]`
  - Uploaded PDFs: `static/uploads/<student_id>_<timestamp>_<filename>.pdf`
  - Generated QRs: `static/qrcodes/qr_<hash[:16]>.png`
- **Bulk Issuance:** `[STATED]` Not implemented. The current system issues certificates individually.

---

## 7. CERTIFICATE VALIDATION

- **Verification Input Modalities (`client_portal/templates/verify.html`):** `[STATED]`
  1. *Manual SHA-256 Input:* Direct string paste into text input.
  2. *QR Image File Upload:* File picker where `html5-qrcode` decodes the hash client-side (with backend `pyzbar` fallback).
  3. *Live Optical Camera Scan:* Webcam viewfinder powered by `Html5QrcodeScanner` (`fps: 10`, `qrbox: 250px`).
- **Complete Verification Algorithm (`client_portal/app.py`):** `[STATED]`
  1. Sanitize incoming `cert_hash` string.
  2. Query MongoDB collection `certificates` where `hash == cert_hash`.
  3. *Validation Check 1:* If certificate does not exist in MongoDB → Return status `INVALID`, message: `"Invalid Hash"`.
  4. *Validation Check 2 (Privacy Gatekeeper):* Inspect `visibility` field.
     - If `visibility == "private"`:
       - Check active session: `session.get("role")` must be `"institute"` or `"office"`.
       - Check active email: `session.get("email")` must be included in `allowed_viewers` array (case-insensitive).
       - If either condition fails → Return status `INVALID`, message: `"Certificate not found or is set to Private."` (**Blockchain call is aborted**).
  5. *Validation Check 3 (On-Chain Proof):* If public or authorized:
     - Connect to Ethereum smart contract via Web3.py.
     - Execute read call: `isValid, studentId, issuer, timestamp = contract.functions.verifyCertificate(cert_hash).call()`.
  6. *Validation Check 4:* If `isValid == true`:
     - Return status `VALID`, displaying student ID, recipient name, department, score, experience, remarks, issuer name, issuer type, on-chain wallet address, block issue date, and direct download links to the PDF.
  7. *Validation Check 5:* If `isValid == false`:
     - Return status `INVALID`, message: `"Certificate hash is not registered on the Blockchain."`
- **Result States:** `[STATED]`
  - `VALID`: Authenticated genuine record verified on the Ethereum ledger and permitted by privacy rules.
  - `INVALID`: Counterfeit hash, unregistered hash, private restricted credential, or offline database/chain.
- **Revocation & Expiry:** `[STATED]` 
  - Issuer authorization can be revoked on-chain via `removeIssuer(address)`.
  - Individual certificates cannot be deleted from the immutable blockchain once issued; however, an account or student can be revoked in MongoDB (`status: "revoked"`).

---

## 8. BACKEND

- **Language & Framework:** `[STATED]` Python `3.13.7` with Flask `3.0.3`.
- **Architecture:** `[STATED]` Decoupled microservices architecture comprising two standalone Flask apps running on different HTTP ports, communicating via MongoDB and shared Python modules.
- **Directory Structure:**
  ```text
  c:\Users\gilla\Downloads\Cert-veri\
  ├── admin_portal/                  # Service A: Governance Authority (Port 5000)
  │   ├── app.py                     # Master Admin routing and Web3 governance logic
  │   └── templates/
  │       ├── accounts.html          # Global user directory and on-chain revocation UI
  │       ├── login.html             # Master Admin login console
  │       └── requests.html          # Issuer accreditation and wallet assignment queue
  ├── client_portal/                 # Service B: Client Operations (Port 5001)
  │   ├── app.py                     # Operations hub: Auth, issuance, privacy, verification
  │   └── templates/
  │       ├── index.html             # Landing page with dual Login & Registration tabs
  │       ├── issuer_dashboard.html  # Accredited issuer issuance form & history table
  │       ├── student_dashboard.html # Student credential vault & privacy whitelist manager
  │       └── verify.html            # Public verification engine (Manual & Optical QR)
  ├── contract/                      # Smart Contract Layer
  │   ├── CertificateRegistry.sol    # Solidity RBAC smart contract
  │   └── CertificateRegistry_abi.json # Compiled contract ABI
  ├── shared/                        # Shared Utilities & Connectors
  │   ├── auth.py                    # Password hashing via werkzeug.security
  │   ├── db.py                      # Centralized PyMongo database connection
  │   ├── utils.py                   # Multi-field SHA-256 hasher & QR code generator
  │   └── web3_client.py             # Web3 RPC client & EIP-55 address sanitizer
  ├── static/                        # Presentation & Media Assets
  │   ├── interactions.js            # Client-side scroll progress, spotlights, transitions
  │   ├── logo.png                   # Shield & blockchain credential logo emblem
  │   ├── styles.css                 # Stratwell dark obsidian design system
  │   ├── qrcodes/                   # Generated PNG QR codes
  │   └── uploads/                   # Uploaded certificate PDF documents
  ├── .env                           # Environment configurations & ports
  ├── deploy_contract.py             # Solc compilation and deployment script
  ├── requirements.txt               # Pinned Python package dependencies
  └── run.py                         # Simultaneous microservices launcher script
  ```

### Complete API & Endpoint Inventory

#### Service A: Admin Governance Portal (Port 5000)
| HTTP Method & Path | Auth Required | Purpose / Request Body | Response / Redirect |
|---|---|---|---|
| `GET /` | None | Root entrypoint. Checks if admin is logged in. | Redirects to `/admin/requests` or `/admin/login`. |
| `GET, POST /admin/login` | None | Submits `username` and `password`. Validates against env `ADMIN_USER` / `ADMIN_PASSWORD`. | Success: Sets session, redirects to `/admin/requests`. Fail: Flashes error. |
| `GET /admin/logout` | None | Clears session. | Redirects to `/admin/login`. |
| `GET /admin/requests` | Master Admin | Queries pending issuer requests and available Ganache accounts (`accounts[1:]`). | Renders `requests.html` with approval queue and approved issuers table. |
| `GET /admin/accounts` | Master Admin | Queries `students`, `institutes`, and `offices` collections. | Renders `accounts.html` showing full identity directory and revocation controls. |
| `POST /admin/approve/<role>/<user_id>` | Master Admin | Form: `wallet_address`. Calls `addIssuer(wallet)` on smart contract; updates Mongo status to `"approved"`. | Flashes confirmation; redirects to `/admin/requests`. |
| `POST /admin/reject/<role>/<user_id>` | Master Admin | Rejection handler; sets Mongo status to `"rejected"`. | Flashes note; redirects to `/admin/requests`. |
| `POST /admin/revoke/<role>/<user_id>` | Master Admin | If institute/office: calls `removeIssuer(wallet)` on smart contract. Sets Mongo status to `"revoked"`. | Flashes revocation status; redirects to `/admin/accounts`. |

#### Service B: Client Operations Portal (Port 5001)
| HTTP Method & Path | Auth Required | Purpose / Request Body | Response / Redirect |
|---|---|---|---|
| `GET /` | None | Landing page. Checks session. | If logged in, redirects to respective dashboard; else renders `index.html`. |
| `POST /signup` | None | Form: `role` (`student`, `institute`, `office`), `name`, `email`, `password`, `student_id`. | Hashes password. If student: `status: "active"`. If issuer: `status: "pending"`. Redirects to `/`. |
| `POST /login` | None | Form: `role`, `email`, `password`. Validates hash. If issuer: verifies `status == "approved"`. | Sets session (`user_id`, `role`, `wallet_address`, etc.); redirects to respective dashboard. |
| `GET /logout` | None | Clears session. | Flashes message; redirects to `/`. |
| `GET /student/dashboard` | Student | Queries certificates by student ID / email. Normalizes record properties. | Renders `student_dashboard.html` with credential cards and privacy tools. |
| `POST /student/cert/privacy/<cert_hash>` | Student | Form: `visibility` (`"public"` or `"private"`), `allowed_emails` (comma-separated string). | Splits emails into `allowed_viewers` array; updates certificate document in MongoDB. |
| `GET /issuer/dashboard` | Approved Issuer | Queries certificates issued by logged-in issuer name. | Renders `issuer_dashboard.html` with issuance form and issuance ledger table. |
| `POST /issue_certificate` | Approved Issuer | Form: `student_id`, `recipient_name`, `department`, `score`, `experience`, `remarks`, `pdf_file`. | Saves PDF, computes SHA-256 hash, generates QR, calls `issueCertificate` on-chain, inserts MongoDB record. |
| `GET, POST /verify` | Public | Form: `cert_hash` or `qr_file`. Executes Off-Chain Privacy Gatekeeper check, then Web3 verify call. | Renders `verify.html` with `VALID` or `INVALID` results. |

---

## 9. DATABASE AND STORAGE

- **Database System:** `[STATED]` MongoDB (accessed locally via PyMongo `4.8.0` at `mongodb://localhost:27017/cert_verify_db`).
- **Database Name:** `[STATED]` `cert_verify_db`

### Collection Schemas

#### 1. `students` Collection
```json
{
  "_id": "ObjectId",
  "student_id": "String (e.g. '1608-24-733-108')",
  "name": "String (e.g. 'ROHITHCHANDRA')",
  "email": "String (e.g. 'student@college.edu')",
  "password_hash": "String (pbkdf2:sha256:...)",
  "status": "String ('active' | 'revoked')",
  "created_at": "ISODate"
}
```

#### 2. `institutes` Collection
```json
{
  "_id": "ObjectId",
  "name": "String (e.g. 'MECS Engineering College')",
  "email": "String (e.g. 'mecs1608@gmail.com')",
  "password_hash": "String (pbkdf2:sha256:...)",
  "status": "String ('pending' | 'approved' | 'revoked')",
  "wallet_address": "String (EIP-55 checksummed Ethereum address '0x...') or null",
  "created_at": "ISODate"
}
```

#### 3. `offices` Collection
```json
{
  "_id": "ObjectId",
  "name": "String (e.g. 'Oracle Corporation')",
  "email": "String (e.g. 'oracle@gmail.com')",
  "password_hash": "String (pbkdf2:sha256:...)",
  "status": "String ('pending' | 'approved' | 'revoked')",
  "wallet_address": "String (EIP-55 checksummed Ethereum address '0x...') or null",
  "created_at": "ISODate"
}
```

#### 4. `certificates` Collection
```json
{
  "_id": "ObjectId",
  "student_id": "String",
  "student_email": "String or null",
  "input_id": "String",
  "recipient_name": "String",
  "name": "String",
  "department": "String",
  "score": "String (e.g. '9.4 CGPA')",
  "experience": "String (e.g. '6 Months Internship')",
  "remarks": "String (e.g. 'Distinction')",
  "hash": "String (64-char SHA-256 hex digest)",
  "cert_hash": "String (alias for hash)",
  "pdf_path": "String (filename in static/uploads/)",
  "cert_pdf": "String (alias for pdf_path)",
  "qr_path": "String (filename in static/qrcodes/)",
  "qr_code": "String (alias for qr_path)",
  "issuer_name": "String",
  "issuer_type": "String ('institute' | 'office')",
  "tx_hash": "String (Ethereum transaction hash '0x...')",
  "visibility": "String ('public' | 'private')",
  "allowed_viewers": ["Array of lowercase email strings"],
  "created_at": "ISODate"
}
```

---

## 10. FRONTEND

- **Framework & Templating:** `[STATED]` Server-rendered HTML5 with Jinja2 templating, scoped CSS, and vanilla client-side JavaScript.
- **Styling Architecture (`static/styles.css`):** `[STATED]` 
  - *Color Palette:* Obsidian background (`#06070a`), elevated dark glass surfaces (`rgba(14, 18, 28, 0.75)`), border accents (`rgba(56, 189, 248, 0.5)`), luminous cyan accents (`#38bdf8`), and status alerts (`#10b981`, `#f59e0b`, `#ef4444`).
  - *Design System:* Inspired by Stratwell modern high-tech aesthetics, featuring ambient radial lighting, floating luminous architectural light arcs (`.hero-arc-bg`), glassmorphic backdrop filters (`blur(20px)`), crisp white pill CTA buttons, and status indicator pills.
- **Client Interaction Engine (`static/interactions.js`):** `[STATED]`
  - *Scroll Progress Bar:* Fixed 3px neon gradient bar (`#scroll-progress`) tracking document scroll percentage.
  - *Immersive Page Transitions:* Intercepts internal `<a>` clicks to run a 180ms smooth blur-and-slide exit transition before navigation, providing a Single-Page Application (SPA) feel without white flashes.
  - *Scroll Reveal (`IntersectionObserver`):* Progressively animates cards, metrics, and tables into view as the user scrolls.
  - *Card Spotlight Effect:* Tracks mouse coordinates (`--mouse-x`, `--mouse-y`) across `.card` surfaces to render an interactive neon radial highlight.
  - *Click-to-Copy:* Clicking any Ethereum address or SHA-256 hash automatically copies it to the clipboard and triggers a floating glass toast notification (`#certchain-toast`).
- **Brand Identity (`static/logo.png`):** `[STATED]` High-resolution shield and blockchain credential emblem displayed at `34px × 34px` with a luminous cyan drop shadow.

---

## 11. AUTHENTICATION, SECURITY AND PRIVACY

- **Authentication Mechanism:** `[STATED]`
  - *Master Admin:* Environment-configured credentials (`ADMIN_USER` / `ADMIN_PASSWORD`) verified at `/admin/login`.
  - *Students & Issuers:* Form-based login verified via `werkzeug.security.check_password_hash`. Plaintext passwords are automatically upgraded to secure salted hashes upon first login.
- **Session Security:** `[STATED]` Handled by Flask signed cookies using separate secret keys for each portal: `SECRET_KEY_ADMIN` and `SECRET_KEY_CLIENT`.
- **Role-Based Access Control (RBAC):** `[STATED]`
  - Python decorators `@admin_required`, `@student_required`, and `@issuer_required` guard every privileged route.
  - Smart contract modifier `onlyMasterAdmin` restricts `addIssuer` and `removeIssuer`.
  - Smart contract modifier `onlyAuthorizedIssuer` restricts `issueCertificate`.
- **Threat Model & Countermeasures:** `[INFERRED]`
  - *Certificate Forgery / Alteration:* Prevented by SHA-256 hashing combining metadata and document bytes. Tampered files produce a mismatched hash that fails on-chain lookup.
  - *Unauthorized Credential Issuance:* Prevented by smart contract RBAC. Unregistered addresses calling `issueCertificate` trigger EVM revert (`"Access denied: Unauthorized issuer"`).
  - *Credential Replay / Duplication:* Prevented by smart contract check `require(!certificates[_hash].exists)`.
  - *Privacy Leakage / Academic Surveillance:* Prevented by the Off-Chain Privacy Gatekeeper. Setting visibility to `"private"` ensures unauthenticated or non-whitelisted verifiers receive immediate denial without revealing student grades or querying the blockchain.
  - *Compromised Issuer Entity:* Master Admin can immediately execute `removeIssuer(wallet)` on-chain and set status to `"revoked"` in MongoDB, instantly stripping signing and login privileges.

---

## 12. COMPLETE TECH STACK TABLE

| Layer | Technology | Version | Purpose | Why Chosen |
|---|---|---|---|---|
| **Language** | Python | `3.13.7` | Primary backend runtime environment. | `[INFERRED]` Standard for data science, cryptographic scripting, and rapid microservices development. |
| **Web Framework** | Flask | `3.0.3` | Dual lightweight HTTP microservices. | `[STATED]` Minimalist, flexible WSGI framework ideal for decoupled architectures and custom session management. |
| **Smart Contracts** | Solidity | `^0.8.0` (solc `0.8.0`) | Smart contract implementation on EVM. | `[STATED]` Industry standard language for EVM-based decentralized logic and state storage. |
| **Solidity Compiler** | `py-solc-x` | `2.0.2` | Python wrapper for compiling Solidity. | `[STATED]` Programmatic compilation and ABI extraction inside `deploy_contract.py`. |
| **Blockchain Client** | Web3.py (`web3`) | `6.20.0` | Ethereum JSON-RPC client library. | `[STATED]` Official Python library for signing EVM transactions, ABI encoding, and EIP-55 address handling. |
| **Local Blockchain** | Ganache Desktop | v7.x (EVM Merge) | Local private Ethereum test network. | `[STATED]` Instant mining, pre-funded test accounts, zero gas expenditure, and deterministic RPC testing. |
| **Database Server** | MongoDB Community | `7.0.x` | NoSQL document persistence. | `[STATED]` Schema flexibility for handling varied student records, certificate metadata, and whitelisting arrays. |
| **Database Driver** | PyMongo | `4.8.0` | MongoDB driver for Python. | `[STATED]` Native, high-performance connection pooling and query builder for Python applications. |
| **Password Security** | Werkzeug | `3.0.3` | Cryptographic password hashing. | `[STATED]` Secure PBKDF2/SHA-256 salted hashing replacing deprecated plaintext credentials. |
| **QR Generation** | `qrcode` | `7.4.2` | Generation of PNG QR codes. | `[STATED]` Generates standard QR matrix images holding certificate hashes. |
| **Image Processing** | Pillow (PIL) | `10.4.0` | Image handling and byte rasterization. | `[STATED]` Prerequisite image processing for QR code rasterization and verification file decoding. |
| **Barcode/QR Decode**| `pyzbar` | `0.1.9` | Backend optical barcode decoding. | `[STATED]` Server-side fallback for decoding QR images uploaded by verifiers. |
| **Browser QR Scan** | `html5-qrcode` | Unpkg CDN (v2.x) | Client-side camera and image scanning. | `[STATED]` Zero-install optical camera scanning and client-side image decoding in web browsers. |
| **Environment Mgmt**| `python-dotenv` | `1.0.1` | Environment variable management. | `[STATED]` Secure configuration decoupling for port numbers, secret keys, and RPC endpoints. |
| **Frontend Styling** | Vanilla CSS3 / HTML5 | Responsive | Stratwell-inspired dark obsidian theme. | `[STATED]` Maximum performance, lightweight footprint, and fine-grained control over glassmorphic effects. |
| **Client Scripts** | Vanilla JavaScript | ES6+ | Scroll interactions and transitions. | `[STATED]` Native DOM event handling, IntersectionObserver, and clipboard integration without heavy JS frameworks. |

---

## 13. DELIVERABLES

| Deliverable | Status | Evidence / Location |
|---|---|---|
| **Service A: Admin Governance Portal** | Done | [`admin_portal/app.py`](./admin_portal/app.py), templates under [`admin_portal/templates/`](./admin_portal/templates/) |
| **Service B: Client Operations Portal** | Done | [`client_portal/app.py`](./client_portal/app.py), templates under [`client_portal/templates/`](./client_portal/templates/) |
| **RBAC Smart Contract** | Done | [`contract/CertificateRegistry.sol`](./contract/CertificateRegistry.sol) |
| **Contract Deployment Script** | Done | [`deploy_contract.py`](./deploy_contract.py) |
| **Dual-Service Launcher** | Done | [`run.py`](./run.py) |
| **Shared Persistence & Web3 Connectors** | Done | [`shared/db.py`](./shared/db.py), [`shared/web3_client.py`](./shared/web3_client.py) |
| **Cryptographic Utilities & Auth** | Done | [`shared/utils.py`](./shared/utils.py), [`shared/auth.py`](./shared/auth.py) |
| **Design System & Interaction Engine** | Done | [`static/styles.css`](./static/styles.css), [`static/interactions.js`](./static/interactions.js), [`static/logo.png`](./static/logo.png) |
| **Package Dependency Manifest** | Done | [`requirements.txt`](./requirements.txt) |
| **Formal Project Documentation** | Done | [`context.md`](./context.md) |
| **Presentation Slide Deck** | `[NOT DECIDED]` | Not present in repository tree. |
| **Project Final Report (PDF/Docx)** | `[NOT DECIDED]` | Not present in repository tree. |
| **Demonstration Video / Screencast** | `[NOT DECIDED]` | Not present in repository tree. |

---

## 14. IMPLEMENTATION STATUS AND TIMELINE

- **Implemented in Tracked Source:** `[STATED]` Complete working implementation of all Phase 1–7 requirements: decoupled Flask microservices, smart contract RBAC, Ganache contract deployment, MongoDB multi-collection schema, password hashing, tamper-proof SHA-256 metadata hashing, QR code generation, browser camera scanning, off-chain privacy gatekeeper, on-chain issuer approval and account revocation, and high-tech dark obsidian UI.
- **Milestones & Deadlines:** `[NOT DECIDED]` No formal academic project calendar or milestone schedule is recorded in the codebase.
- **Division of Work Among Team Members:** `[NOT DECIDED]` Individual student contributions are not distinguished in commit logs or source files.

---

## 15. TESTING AND DEPLOYMENT PLAN

*Not Required* (as explicitly instructed in prompt).

---

## 16. DIFFERENTIATORS AND NOVELTY CLAIMS

1. **Physical Microservices Decoupling:** Unlike standard single-server student project monoliths, CertChain cleanly separates Master Governance (Port 5000) from Client Operations (Port 5001), ensuring administrators have zero certificate issuance capabilities and issuers have zero governance privileges.
2. **On-Chain Role-Based Access Control with Dynamic Revocation:** Issuers are not hardcoded; they are dynamically registered, authorized, and revoked on the smart contract (`addIssuer` and `removeIssuer`) by the Master Admin.
3. **Off-Chain Privacy Gatekeeper:** Protects student confidentiality by intercepting public verification attempts before they reach the blockchain. Students retain complete sovereignty to make certificates `"private"` and specify an access whitelist of permitted organization emails.
4. **Multi-Field Deterministic Byte-Level Hashing:** The certificate digest binds student ID, full legal name, department, GPA score, experience, and remarks concatenated directly with the raw binary byte stream of the original PDF document.
5. **Multi-Modal Verification Engine:** Verifiers can choose between manual 64-character hash entry, drag-and-drop QR graphic upload, or live optical camera scanning via WebRTC.
6. **Stratwell High-Tech Glassmorphic Aesthetics:** Luxury obsidian UI featuring interactive mouse-tracking spotlights, scroll progress bars, pulsing status indicators, and smooth page exit transitions.

---

## 17. KNOWN LIMITATIONS, RISKS AND OPEN QUESTIONS

1. **Local Testnet Dependency:** `[STATED]` The system currently binds to a local Ganache instance (`http://127.0.0.1:7545`). Deployment to public testnets (Sepolia/Amoy) requires adding private key signing logic with gas estimation rather than relying on unlocked node accounts.
2. **Custodial Server-Side Web3 Signing:** `[INFERRED]` Issuers do not sign transactions through their own client-side browser wallets (e.g., MetaMask). The backend server signs the transaction using the issuer's assigned Ganache address.
3. **Local Filesystem Storage:** `[STATED]` Uploaded PDF files and generated QR images are saved to local directories (`static/uploads/`, `static/qrcodes/`). If the server container or disk fails, local files could be lost unless backed up or migrated to decentralized storage (IPFS/Arweave).
4. **Cross-System Atomic Rollback Absence:** `[INFERRED]` Certificate issuance executes in sequence: Save PDF → Hash → On-chain transaction → Save MongoDB record. While transactions are confirmed via receipts, a failure in the final MongoDB write could leave an orphaned on-chain hash without an accompanying database entry.
5. **Session Cookies on HTTP:** `[STATED]` Flask session cookies are signed with secret keys, but run over unencrypted HTTP in local development. Production deployment requires HTTPS/TLS with `SESSION_COOKIE_SECURE = True`.

---

## 18. OVERLAP SELF-CHECK

*Note: The counterpart project's exact title was provided as `[PASTE THE OTHER TITLE HERE]`. Below is an analytical overlap evaluation assuming a typical counterpart project in the same domain (e.g., "Blockchain-based Certificate Verification System").*

| Functional Domain | Would Counterpart Need It? | Does My Project Cover It? | Divergence / Differentiation Justification |
|---|---|---|---|
| **Smart Contract Storage** | **Yes** | **Yes** | Both projects require an on-chain ledger to store certificate hashes. CertChain differentiates with a dedicated `CertificateRegistry` struct, `authorizedIssuers` mapping, and dynamic `removeIssuer()` revocation. |
| **Certificate Verification** | **Yes** | **Yes** | Both projects require verifiers to confirm hash authenticity. CertChain uniquely intercepts verification with an **Off-Chain Privacy Gatekeeper** that checks email whitelists before querying the blockchain. |
| **Monolithic vs Decoupled Architecture** | **Partly** (Counterpart likely built a single monolith) | **Yes (Decoupled)** | CertChain runs as two physically isolated microservices (Service A on Port 5000 and Service B on Port 5001) with distinct session secrets and role boundaries. |
| **Student Privacy Whitelisting** | **No** (Unique to CertChain) | **Yes** | Standard student projects make all issued certificates completely public. CertChain gives students a dashboard toggle for `"public"` vs `"private"` with specific organization email access controls. |
| **On-Chain Issuer Revocation** | **Partly** | **Yes** | Counterpart projects rarely implement revocation or only allow contract owners to delete hashes. CertChain allows the Master Admin to revoke institution signing privileges directly on the smart contract. |
| **Multi-Modal QR Camera Scanner** | **Partly** | **Yes** | CertChain integrates both in-browser client-side WebRTC scanning via `html5-qrcode` and server-side fallback decoding via `pyzbar`. |
| **Multi-Field Document Hashing** | **Partly** | **Yes** | Counterpart projects typically hash only the PDF file or student ID. CertChain concatenates six distinct metadata fields with the raw PDF binary stream before executing SHA-256. |

---

## 19. FEATURE INVENTORY TABLE

| Feature | Status | Layer | Actor Who Uses It | Would Counterpart Need It? |
|---|---|---|---|---|
| **Decoupled Governance Service (Port 5000)** | Implemented | Backend / Frontend | Master Admin | **Partly** (Most college projects use a single monolith). |
| **Decoupled Operations Service (Port 5001)** | Implemented | Backend / Frontend | Issuers, Students, Verifiers | **Partly** (Merged into monolith in standard projects). |
| **Simultaneous Process Runner (`run.py`)** | Implemented | Infrastructure | System Operator | **No** (Specific to microservices architectures). |
| **Smart Contract RBAC (`addIssuer`)** | Implemented | On-Chain / Backend | Master Admin | **Yes** (Essential for authorizing institutions). |
| **Smart Contract Issuer Revocation (`removeIssuer`)** | Implemented | On-Chain / Backend | Master Admin | **Partly** (Often omitted in basic college projects). |
| **Smart Contract Certificate Issuance** | Implemented | On-Chain | Accredited Issuers | **Yes** (Core requirement of all certificate projects). |
| **Smart Contract Read Verification** | Implemented | On-Chain | Public Verifiers | **Yes** (Core requirement of all certificate projects). |
| **Hashed Password Authentication** | Implemented | Backend / DB | All Users | **Yes** (Basic web application security standard). |
| **Multi-Collection Database Schema** | Implemented | Database | Backend Services | **Yes** (Separating students, institutes, and certificates). |
| **Issuer Registration & Approval Queue** | Implemented | Backend / Frontend | Master Admin & Issuers | **Partly** (Basic projects often hardcode issuer accounts). |
| **Master Admin Global Account Control** | Implemented | Backend / Frontend | Master Admin | **Partly** (Centralized account governance). |
| **Multi-Field SHA-256 Tamper-Proof Hashing** | Implemented | Backend (Cryptographic) | Issuers | **Partly** (Differentiates by hashing metadata + PDF bytes). |
| **QR Code PNG Generation** | Implemented | Backend / Filesystem | Issuers & Students | **Yes** (Standard visual verification artifact). |
| **Student Credential Vault Dashboard** | Implemented | Frontend / Backend | Students | **Yes** (Students need to view their certificates). |
| **Off-Chain Privacy Gatekeeper (`/verify`)** | Implemented | Backend / DB | Students & Verifiers | **No** (Unique privacy feature developed for CertChain). |
| **Student Whitelist Access Configuration** | Implemented | Frontend / Backend | Students | **No** (Directly differentiates CertChain). |
| **Manual Hash Verification Form** | Implemented | Frontend / Backend | Public Verifiers | **Yes** (Universal fallback verification mode). |
| **In-Browser WebRTC Camera QR Scanner** | Implemented | Frontend | Public Verifiers | **Partly** (Camera scanning elevates baseline projects). |
| **Server-Side Fallback QR File Decoding** | Implemented | Backend (`pyzbar`) | Public Verifiers | **Partly** (Resilience feature for uploaded QR images). |
| **Stratwell Dark Obsidian UI & Transitions** | Implemented | Frontend (CSS/JS) | All Users | **Partly** (Visual presentation quality differentiator). |
| **Click-to-Copy Monospace Tooltips** | Implemented | Frontend (JS) | All Users | **No** (Custom tactile UX enhancement). |
| **Top Luminous Scroll Progress Indicator** | Implemented | Frontend (CSS/JS) | All Users | **No** (Custom visual interaction). |

---

## 20. UNANSWERED QUESTIONS

1. `[NOT DECIDED]` What are the exact assigned project titles for your project and your friend's counterpart project?
2. `[NOT DECIDED]` What specific feedback or critique did the evaluator give regarding the exact areas where the two projects appeared identical?
3. `[NOT DECIDED]` Is there an intention to deploy this system onto a public Ethereum testnet (e.g., Sepolia or Polygon Amoy) before final evaluation, or is local Ganache accepted for presentation?
4. `[NOT DECIDED]` Should decentralized file storage (IPFS / Pinata) be introduced in a future phase to replace the local `static/uploads/` directory?
5. `[NOT DECIDED]` What formal evaluation criteria or marking rubric was provided for the college project submission?

---

## 21. RAW EXTRAS

- **Legacy Monolithic Files:** `[STATED]` The project contains older reference files (`contract/Certificate.sol`, `Certificate.sol`, and legacy templates under `templates/`) from the pre-refactored monolithic prototype. The active, authoritative microservices system is strictly located under `admin_portal/`, `client_portal/`, `contract/CertificateRegistry.sol`, and `shared/`.
- **EIP-55 Checksum Utility:** `[STATED]` `clean_eth_address()` was explicitly constructed to prevent Web3.py ABI type crashes caused by copying Ganache UI text that included trailing account labels (e.g. `0x... BALANCE`).
- **Transparent Password Hash Migration:** `[STATED]` In `client_portal/app.py`, the login handler contains an automatic migration block: if a legacy user document still contains a plaintext `password` field, upon entering the correct password, the system hashes it via `werkzeug.security.generate_password_hash`, saves `password_hash`, and unsets the plaintext field.
- **Port Configurations in `.env`:** `[STATED]`
  - `ADMIN_PORT=5000`
  - `CLIENT_PORT=5001`
  - `GANACHE_URL=http://127.0.0.1:7545/`
  - `MONGO_URI=mongodb://localhost:27017/cert_verify_db`
  - `CONTRACT_ADDRESS=0x8d84038E52b4a03B5934c8a918C0916d2fD1bb1D`

---

*Final Check: All 21 sections have been exhaustively completed and verified against the live repository code and configurations. Section 15 is explicitly marked "Not Required" as requested.*
