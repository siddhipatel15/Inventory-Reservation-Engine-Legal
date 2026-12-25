# Security Architecture & OWASP Review

## 1. Authentication & Token Strategy

- **Password hashing:** Argon2id via `argon2-cffi` (`time_cost=2`, `memory_cost=65536`, `parallelism=2`).
- **Access tokens:** Short-lived JWTs (`PyJWT`, default `15` min) verified on signature, allowed algorithm (`HS256`/`HS384`/`HS512`), `exp`, `sub`, `iss`, and `aud`. Kept strictly in memory in the React SPA (never `localStorage`).
- **Refresh tokens:** High-entropy opaque tokens stored SHA-256 hashed in `refresh_tokens`, rotated on use, delivered via `HttpOnly`, `SameSite=Lax`, `Secure` (production) cookies with double-submit `X-CSRF-Token` validation on `/auth/refresh`.
- **Account lifecycle:** Inactive users (`is_active=false`) are rejected at authentication and on every protected request.

## 2. Role-Based Access Control (Permission Matrix — Deny by Default)

| Permission | ADMIN | INVENTORY_MANAGER | STAFF |
|---|:-:|:-:|:-:|
| `users:read`, `users:write` | ✓ | — | — |
| `audit:read` | ✓ | — | — |
| `reconciliation:run` | ✓ | — | — |
| `metrics:read` | ✓ | — | — |
| `categories:read`, `products:read`, `inventory:read` | ✓ | ✓ | ✓ |
| `categories:write`, `suppliers:*`, `products:write`, `inventory:write`, `inventory:history`, `analytics:read` | ✓ | ✓ | — |
| `orders:read_all`, `reservations:read_all`, `reservations:manage_all` | ✓ | ✓ | — |
| `orders:read_own`, `orders:write`, `reservations:read_own`, `reservations:write` | ✓ | ✓ | ✓ |
| `notifications:read` | ✓ | ✓ | ✓ |

## 3. OWASP Top 10 Controls

- **Broken Access Control:** Deny-by-default `require_permission()` dependencies plus `ensure_resource_owner_or_manager()` ownership checks.
- **Cryptographic Failures:** Argon2id hashing, hashed refresh tokens, production startup validator rejects weak/placeholder `JWT_SECRET_KEY`, `COOKIE_SECURE=false`, or `APP_DEBUG=true`.
- **Injection:** Parameterized SQLAlchemy ORM queries everywhere; formula-injection neutralization (`'`, `=`, `+`, `-`, `@`, `\t`, `\r`) in CSV exports.
- **Rate Limiting:** Redis atomic Lua script (`INCR` + `EXPIRE`) with separate buckets (`login`, `read`, `reservations`, `bulk_reservations`, `admin`). Auth & abuse-sensitive write endpoints fail closed (`503`) if Redis is unavailable.
- **Headers & CORS:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` on `/api/*`, strict explicit CORS origins, request body size cap (`MAX_REQUEST_BODY_BYTES`).
- **Logging & Audit:** Regex redaction in structured JSON logs and recursive key redaction in `audit_logs.sanitized_metadata`.
- **Network Isolation:** PostgreSQL and Redis have no public ports in `docker-compose.yml`; Nginx blocks `/metrics` externally.

## 4. Security Scanning Status

GitHub Actions workflow `.github/workflows/security.yml` runs **Bandit**, **pip-audit**, **Gitleaks**, and **Trivy**. These CLI tools are **not installed** in this sandbox environment, so no scan outputs are fabricated here. Run them via CI or locally after installing `requirements-dev.txt`.
