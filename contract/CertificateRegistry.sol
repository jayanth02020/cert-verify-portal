// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title CertificateRegistry — RBAC Edition
 * @dev Governed by Master Admin; certificates issued exclusively by authorized institutions/offices.
 */
contract CertificateRegistry {
    address public masterAdmin;
    mapping(address => bool) public authorizedIssuers;

    struct Certificate {
        string studentId;
        string hash;
        address issuer;
        uint256 timestamp;
        bool exists;
    }

    // SHA-256 certHash => Certificate
    mapping(string => Certificate) public certificates;

    event IssuerAdded(address indexed issuer, uint256 timestamp);
    event IssuerRemoved(address indexed issuer, uint256 timestamp);
    event CertificateIssued(
        string indexed hash,
        string studentId,
        address indexed issuer,
        uint256 timestamp
    );

    modifier onlyMasterAdmin() {
        require(msg.sender == masterAdmin, "Access denied: MasterAdmin only");
        _;
    }

    modifier onlyAuthorizedIssuer() {
        require(authorizedIssuers[msg.sender], "Access denied: Unauthorized issuer");
        _;
    }

    constructor() {
        masterAdmin = msg.sender;
    }

    /**
     * @notice Authorizes a new issuer address (Institute or Office).
     */
    function addIssuer(address _issuer) external onlyMasterAdmin {
        require(_issuer != address(0), "Invalid address");
        require(!authorizedIssuers[_issuer], "Issuer already authorized");
        authorizedIssuers[_issuer] = true;
        emit IssuerAdded(_issuer, block.timestamp);
    }

    /**
     * @notice Revokes an issuer's authorization on-chain.
     */
    function removeIssuer(address _issuer) public onlyMasterAdmin {
        authorizedIssuers[_issuer] = false;
        emit IssuerRemoved(_issuer, block.timestamp);
    }

    /**
     * @notice Issues a tamper-proof certificate record on the blockchain.
     */
    function issueCertificate(string memory _studentId, string memory _hash) external onlyAuthorizedIssuer {
        require(!certificates[_hash].exists, "Certificate hash already registered on-chain");

        certificates[_hash] = Certificate({
            studentId: _studentId,
            hash: _hash,
            issuer: msg.sender,
            timestamp: block.timestamp,
            exists: true
        });

        emit CertificateIssued(_hash, _studentId, msg.sender, block.timestamp);
    }

    /**
     * @notice Public verification query returning certificate authenticity and metadata.
     */
    function verifyCertificate(string memory _hash) external view returns (
        bool isValid,
        string memory studentId,
        address issuer,
        uint256 timestamp
    ) {
        Certificate memory cert = certificates[_hash];
        return (cert.exists, cert.studentId, cert.issuer, cert.timestamp);
    }
}
