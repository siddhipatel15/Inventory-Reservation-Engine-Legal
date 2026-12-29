"""V4.0 Security, Integrations, Custom Reports, MFA, Audit Integrity & Recovery endpoints."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.integrations.security import generate_api_key, validate_webhook_url
from app.models.user import User
from app.models.v4_enterprise import (
    AuditIntegrityRecord,
    BackupRecord,
    MfaCredential,
    MfaRecoveryCode,
    ReportSchedule,
    ReportTemplate,
    ScopedApiKey,
    UserSession,
    WebhookEndpoint,
)
from app.schemas.common import ApiResponse
from app.security.audit_integrity import (
    GENESIS_HASH,
    compute_audit_record_hash,
    verify_audit_chain,
)
from app.security.mfa import (
    decrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp_with_replay_guard,
    xor_encrypt_secret,
)
from app.utils.datetime_utils import utc_now

router = APIRouter(tags=["V4 Security, Integrations & Operations"])


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(min_length=1, max_length=32)


class WebhookIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    url: str = Field(min_length=8, max_length=500)
    subscribed_events: list[str] = Field(min_length=1, max_length=32)


class ReportTemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    data_source: str = Field(min_length=2, max_length=48)
    columns: list[str] = Field(min_length=1, max_length=40)
    filters: dict[str, Any] = Field(default_factory=dict)


class ReportScheduleIn(BaseModel):
    template_id: uuid.UUID
    cadence: str = Field(min_length=3, max_length=24)
    export_format: str = Field(default="pdf", max_length=16)


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class AuditCheckpointIn(BaseModel):
    chain_id: str = Field(default="primary", min_length=2, max_length=64)
    payload_summary: dict[str, Any] = Field(default_factory=dict)


class BackupRecordIn(BaseModel):
    backup_type: str = Field(default="pg_dump", max_length=32)
    status: str = Field(default="COMPLETED", max_length=24)
    size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=500)


# --- Scoped API Keys ---
@router.get("/api-keys", response_model=ApiResponse[list[dict[str, Any]]])
def list_api_keys(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ScopedApiKey).order_by(ScopedApiKey.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="API_KEYS_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(k.id),
                "name": k.name,
                "key_prefix": k.key_prefix,
                "scopes": k.scopes_json,
                "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
                "created_at": k.created_at.isoformat(),
            }
            for k in rows
        ],
    )


@router.post("/api-keys", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    plaintext, prefix, key_hash = generate_api_key()
    rec = ScopedApiKey(
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes_json=payload.scopes,
        created_by=user.id,
    )
    db.add(rec)
    db.commit()
    return ApiResponse(
        success=True,
        code="API_KEY_CREATED",
        message=translator.translate("v4.created", language=language),
        data={
            "id": str(rec.id),
            "name": rec.name,
            "key_prefix": prefix,
            "api_key_once": plaintext,
            "scopes": rec.scopes_json,
        },
    )


@router.post("/api-keys/{key_id}/revoke", response_model=ApiResponse[dict[str, Any]])
def revoke_api_key(
    key_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    rec = db.execute(select(ScopedApiKey).where(ScopedApiKey.id == key_id)).scalar_one_or_none()
    if rec is None:
        raise AppException(status_code=404, code="API_KEY_NOT_FOUND", message_key="v4.not_found")
    rec.revoked_at = utc_now()
    db.commit()
    return ApiResponse(
        success=True,
        code="API_KEY_REVOKED",
        message=translator.translate("v4.updated", language=language),
        data={"id": str(rec.id), "revoked_at": rec.revoked_at.isoformat()},
    )


# --- SSRF-Safe Signed Webhooks ---
@router.get("/webhooks", response_model=ApiResponse[list[dict[str, Any]]])
def list_webhooks(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(WebhookEndpoint).order_by(WebhookEndpoint.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="WEBHOOKS_LISTED",
        message=translator.translate("webhook.listed", language=language),
        data=[
            {
                "id": str(w.id),
                "name": w.name,
                "url": w.url,
                "subscribed_events": w.subscribed_events,
                "is_enabled": w.is_enabled,
                "failure_count": w.failure_count,
            }
            for w in rows
        ],
    )


@router.post("/webhooks", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_webhook(
    payload: WebhookIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    settings = get_settings()
    allow_http = settings.app_env.lower() not in {"prod", "production"}
    ok, reason = validate_webhook_url(payload.url, allow_http_dev=allow_http, resolve_dns=False)
    if not ok:
        raise AppException(
            status_code=400,
            code="WEBHOOK_URL_BLOCKED",
            message_key="webhook.blocked",
            details={"reason": reason},
        )
    signing_secret = f"whsec_{secrets.token_urlsafe(24)}"
    secret_hash = hashlib.sha256(signing_secret.encode("utf-8")).hexdigest()
    ep = WebhookEndpoint(
        name=payload.name.strip(),
        url=payload.url.strip(),
        signing_secret_hash=secret_hash,
        subscribed_events=payload.subscribed_events,
        is_enabled=True,
    )
    db.add(ep)
    db.commit()
    return ApiResponse(
        success=True,
        code="WEBHOOK_CREATED",
        message=translator.translate("webhook.created", language=language),
        data={
            "id": str(ep.id),
            "name": ep.name,
            "url": ep.url,
            "signing_secret_once": signing_secret,
            "is_enabled": ep.is_enabled,
        },
    )


@router.post("/webhooks/{webhook_id}/toggle", response_model=ApiResponse[dict[str, Any]])
def toggle_webhook(
    webhook_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    ep = db.execute(select(WebhookEndpoint).where(WebhookEndpoint.id == webhook_id)).scalar_one_or_none()
    if ep is None:
        raise AppException(status_code=404, code="WEBHOOK_NOT_FOUND", message_key="v4.not_found")
    ep.is_enabled = not ep.is_enabled
    db.commit()
    return ApiResponse(
        success=True,
        code="WEBHOOK_TOGGLED",
        message=translator.translate("v4.updated", language=language),
        data={"id": str(ep.id), "is_enabled": ep.is_enabled},
    )


# --- Custom Report Templates & Schedules ---
@router.get("/report-templates", response_model=ApiResponse[list[dict[str, Any]]])
def list_report_templates(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reports:export")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ReportTemplate).order_by(ReportTemplate.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="REPORT_TEMPLATES_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(t.id),
                "name": t.name,
                "data_source": t.data_source,
                "columns": t.columns_json,
                "filters": t.filters_json,
            }
            for t in rows
        ],
    )


@router.post("/report-templates", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_report_template(
    payload: ReportTemplateIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("reports:export")),
) -> ApiResponse[dict[str, Any]]:
    tpl = ReportTemplate(
        name=payload.name.strip(),
        data_source=payload.data_source.strip(),
        columns_json=payload.columns,
        filters_json=payload.filters,
        created_by=user.id,
    )
    db.add(tpl)
    db.commit()
    return ApiResponse(
        success=True,
        code="REPORT_TEMPLATE_CREATED",
        message=translator.translate("v4.created", language=language),
        data={"id": str(tpl.id), "name": tpl.name},
    )


@router.post("/report-schedules", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_report_schedule(
    payload: ReportScheduleIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reports:export")),
) -> ApiResponse[dict[str, Any]]:
    sched = ReportSchedule(
        template_id=payload.template_id,
        cadence=payload.cadence.upper(),
        export_format=payload.export_format.lower(),
        is_enabled=True,
    )
    db.add(sched)
    db.commit()
    return ApiResponse(
        success=True,
        code="REPORT_SCHEDULE_CREATED",
        message=translator.translate("v4.created", language=language),
        data={"id": str(sched.id), "cadence": sched.cadence, "export_format": sched.export_format},
    )


# --- TOTP MFA & Session Management ---
@router.post("/auth/mfa/enroll", response_model=ApiResponse[dict[str, Any]])
def enroll_mfa(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    settings = get_settings()
    enc_key = settings.mfa_encryption_key or settings.jwt_secret_key
    secret = generate_totp_secret()
    ciphertext = xor_encrypt_secret(secret, enc_key)

    cred = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id)).scalar_one_or_none()
    if cred is None:
        cred = MfaCredential(user_id=user.id, encrypted_secret=ciphertext, is_enabled=False)
        db.add(cred)
    else:
        cred.encrypted_secret = ciphertext
        cred.is_enabled = False
        cred.last_accepted_counter = None

    # Replace recovery codes on re-enrollment.
    existing_codes = list(db.execute(select(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id)).scalars().all())
    for ec in existing_codes:
        db.delete(ec)
    codes_pairs = generate_recovery_codes(8)
    for _, chash in codes_pairs:
        db.add(MfaRecoveryCode(user_id=user.id, code_hash=chash))
    db.commit()

    return ApiResponse(
        success=True,
        code="MFA_ENROLLED",
        message=translator.translate("mfa.enrolled", language=language),
        data={
            "secret_once": secret,
            "recovery_codes_once": [c for c, _ in codes_pairs],
            "is_enabled": False,
        },
    )


@router.post("/auth/mfa/verify", response_model=ApiResponse[dict[str, Any]])
def verify_mfa(
    payload: MfaVerifyIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    cred = db.execute(select(MfaCredential).where(MfaCredential.user_id == user.id).with_for_update()).scalar_one_or_none()
    if cred is None:
        raise AppException(status_code=404, code="MFA_NOT_ENROLLED", message_key="mfa.not_enrolled")
    settings = get_settings()
    enc_key = settings.mfa_encryption_key or settings.jwt_secret_key
    secret = decrypt_secret(cred.encrypted_secret, enc_key)
    ok, counter = verify_totp_with_replay_guard(
        secret, payload.code, last_accepted_counter=cred.last_accepted_counter
    )
    if not ok:
        raise AppException(status_code=400, code="MFA_INVALID_CODE", message_key="mfa.invalid_code")
    cred.last_accepted_counter = counter
    cred.is_enabled = True
    db.commit()
    return ApiResponse(
        success=True,
        code="MFA_VERIFIED",
        message=translator.translate("mfa.verified", language=language),
        data={"is_enabled": True},
    )


@router.get("/auth/sessions", response_model=ApiResponse[list[dict[str, Any]]])
def list_sessions(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(
        db.execute(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .order_by(UserSession.last_active_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return ApiResponse(
        success=True,
        code="SESSIONS_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(s.id),
                "device_label": s.device_label,
                "ip_prefix": s.ip_prefix,
                "last_active_at": s.last_active_at.isoformat(),
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
            }
            for s in rows
        ],
    )


@router.post("/auth/sessions/{session_id}/revoke", response_model=ApiResponse[dict[str, Any]])
def revoke_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    sess = db.execute(
        select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id)
    ).scalar_one_or_none()
    if sess is None:
        raise AppException(status_code=404, code="SESSION_NOT_FOUND", message_key="v4.not_found")
    sess.revoked_at = utc_now()
    db.commit()
    return ApiResponse(
        success=True,
        code="SESSION_REVOKED",
        message=translator.translate("v4.updated", language=language),
        data={"id": str(sess.id), "revoked_at": sess.revoked_at.isoformat()},
    )


# --- Tamper-Evident Audit Integrity Checkpoints ---
@router.post("/audit/integrity/checkpoint", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_audit_checkpoint(
    payload: AuditCheckpointIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("audit:read")),
) -> ApiResponse[dict[str, Any]]:
    last = db.execute(
        select(AuditIntegrityRecord)
        .where(AuditIntegrityRecord.chain_id == payload.chain_id)
        .order_by(AuditIntegrityRecord.seq_number.desc())
        .limit(1)
        .with_for_update()
    ).scalar_one_or_none()
    seq = 1 if last is None else last.seq_number + 1
    prev_hash = GENESIS_HASH if last is None else last.record_hash
    rec_hash = compute_audit_record_hash(
        chain_id=payload.chain_id,
        seq_number=seq,
        prev_hash=prev_hash,
        payload_summary=payload.payload_summary,
    )
    rec = AuditIntegrityRecord(
        chain_id=payload.chain_id,
        seq_number=seq,
        prev_hash=prev_hash,
        record_hash=rec_hash,
        payload_summary=payload.payload_summary,
    )
    db.add(rec)
    db.commit()
    return ApiResponse(
        success=True,
        code="AUDIT_CHECKPOINT_CREATED",
        message=translator.translate("audit.integrity_checkpoint", language=language),
        data={
            "chain_id": rec.chain_id,
            "seq_number": rec.seq_number,
            "prev_hash": rec.prev_hash,
            "record_hash": rec.record_hash,
            "guarantee": "tamper-evident (not tamper-proof)",
        },
    )


@router.get("/audit/integrity/verify", response_model=ApiResponse[dict[str, Any]])
def verify_audit_integrity(
    chain_id: str = "primary",
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("audit:read")),
) -> ApiResponse[dict[str, Any]]:
    rows = list(
        db.execute(
            select(AuditIntegrityRecord)
            .where(AuditIntegrityRecord.chain_id == chain_id)
            .order_by(AuditIntegrityRecord.seq_number.asc())
        )
        .scalars()
        .all()
    )
    result = verify_audit_chain(
        [
            {
                "chain_id": r.chain_id,
                "seq_number": r.seq_number,
                "prev_hash": r.prev_hash,
                "record_hash": r.record_hash,
                "payload_summary": r.payload_summary,
            }
            for r in rows
        ]
    )
    result["guarantee"] = "tamper-evident (not tamper-proof)"
    return ApiResponse(
        success=True,
        code="AUDIT_INTEGRITY_VERIFIED",
        message=translator.translate("audit.integrity_verified", language=language),
        data=result,
    )


# --- Backup & Recovery Records ---
@router.get("/system/recovery", response_model=ApiResponse[dict[str, Any]])
def recovery_status(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    rows = list(db.execute(select(BackupRecord).order_by(BackupRecord.created_at.desc()).limit(25)).scalars().all())
    settings = get_settings()
    return ApiResponse(
        success=True,
        code="RECOVERY_STATUS",
        message=translator.translate("v4.listed", language=language),
        data={
            "backup_retention_days": settings.backup_retention_days,
            "rpo_target": "Documented in docs/DISASTER_RECOVERY.md (requires scheduled pg_dump + WAL)",
            "backups": [
                {
                    "id": str(b.id),
                    "backup_type": b.backup_type,
                    "status": b.status,
                    "size_bytes": b.size_bytes,
                    "checksum_sha256": b.checksum_sha256,
                    "verified_at": b.verified_at.isoformat() if b.verified_at else None,
                    "created_at": b.created_at.isoformat(),
                }
                for b in rows
            ],
        },
    )


@router.post("/system/recovery/backups", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def record_backup(
    payload: BackupRecordIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    rec = BackupRecord(
        backup_type=payload.backup_type,
        status=payload.status.upper(),
        size_bytes=payload.size_bytes,
        checksum_sha256=payload.checksum_sha256,
        notes=payload.notes,
        verified_at=utc_now() if payload.status.upper() == "VERIFIED" else None,
    )
    db.add(rec)
    db.commit()
    return ApiResponse(
        success=True,
        code="BACKUP_RECORDED",
        message=translator.translate("v4.created", language=language),
        data={"id": str(rec.id), "status": rec.status},
    )
