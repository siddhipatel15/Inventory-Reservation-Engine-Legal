# Security Policy

Please report any security vulnerabilities privately to the repository maintainers rather than opening a public issue.

## Key Security Controls
- Argon2id password hashing (`argon2-cffi`)
- Short-lived JWT access tokens + rotating HttpOnly refresh cookies + CSRF validation
- Deny-by-default RBAC and resource ownership checks
- Fail-closed Redis atomic rate limiting for auth and sensitive write endpoints
- Secret redaction in structured logs and audit metadata
- Never commit `.env` files, real secrets, or private TLS keys

See [`docs/SECURITY.md`](docs/SECURITY.md) for the complete architecture and permission matrix.
