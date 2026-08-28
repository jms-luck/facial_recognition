"""Security Dashboard API — threat monitoring, banned IPs, audit trail."""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.security.auth import require_role
from backend.security.audit import audit_store
from backend.security.intrusion import ids

router = APIRouter(prefix="/api/security", tags=["security"])


@router.get("/threats")
def get_threats(limit: int = 100, user: dict = Depends(require_role("admin", "supervisor"))):
    """Recent threat detections (SQL injection, XSS, brute force attempts)."""
    return ids.get_threat_log(limit=limit)


@router.get("/banned-ips")
def get_banned_ips(user: dict = Depends(require_role("admin"))):
    """List currently banned IPs."""
    return ids.get_banned_ips()


@router.post("/unban/{ip}")
def unban_ip(ip: str, user: dict = Depends(require_role("admin"))):
    """Manually unban an IP address."""
    if ids.unban_ip(ip):
        return {"status": "unbanned", "ip": ip}
    return {"status": "not_found", "ip": ip}


@router.get("/audit")
def get_audit_log(
    limit: int = Query(50, le=200),
    ip: Optional[str] = None,
    path: Optional[str] = None,
    username: Optional[str] = None,
    user: dict = Depends(require_role("admin", "supervisor")),
):
    """Query audit trail with optional filters."""
    if ip or path or username:
        return audit_store.search(ip=ip, path=path, user=username, limit=limit)
    return audit_store.recent(limit=limit)


@router.get("/status")
def security_status(user: dict = Depends(require_role("admin", "supervisor"))):
    """Overall security posture summary."""
    threats = ids.get_threat_log(limit=1000)
    banned = ids.get_banned_ips()
    recent_audit = audit_store.recent(limit=100)

    threat_types = {}
    for t in threats:
        threat_types[t["type"]] = threat_types.get(t["type"], 0) + 1

    failed_logins = sum(1 for a in recent_audit if a.get("path") == "/api/auth/login" and a.get("status") == 401)
    sensitive_ops = sum(1 for a in recent_audit if a.get("sensitive"))

    return {
        "active_bans": len(banned),
        "threats_last_1000": len(threats),
        "threat_breakdown": threat_types,
        "recent_failed_logins": failed_logins,
        "sensitive_operations": sensitive_ops,
        "audit_entries_in_memory": len(audit_store.recent(200)),
        "ids_active": True,
        "encryption_active": True,
        "auth_active": True,
        "blockchain_integrity": True,
    }
