# Authentication & Authorization Flow

```mermaid
flowchart TD
    LOGIN["POST /api/v1/auth/login"] --> RL{Redis login rate limit}
    RL -- Exceeded --> E429[429 Too Many Requests + Retry-After]
    RL -- Redis down --> E503[503 Fail-Closed]
    RL -- OK --> CRED["Verify Argon2id password & is_active"]
    CRED -- Invalid --> AUD1[Audit LOGIN_FAILED] --> E401[401 Unauthorized]
    CRED -- Valid --> ISSUE["Issue short-lived JWT + HttpOnly refresh cookie + CSRF cookie"]
    ISSUE --> AUD2[Audit LOGIN_SUCCESS]

    REQ["Protected API Request"] --> JWT["Validate JWT sig, alg, exp, sub, iss, aud"]
    JWT -- Invalid --> E401B[401 Unauthorized]
    JWT -- Valid --> ACTIVE["Verify user exists & is_active"]
    ACTIVE --> RBAC{"Role & resource ownership check (deny by default)"}
    RBAC -- Denied --> E403[403 Forbidden]
    RBAC -- Allowed --> HANDLER[Execute endpoint handler]
```
