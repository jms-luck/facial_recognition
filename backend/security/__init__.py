"""IBVAP Security Module.

Components:
- auth: JWT authentication & role-based access control
- rate_limit: Token-bucket rate limiting per IP
- encryption: AES-256 credential encryption at rest
- headers: OWASP security headers middleware
- intrusion: IDS/IPS with brute-force detection & IP banning
- audit: Security audit trail middleware
- sanitize: Input validation & sanitization utilities
"""
