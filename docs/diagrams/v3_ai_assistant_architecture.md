# AI Assistant Security Architecture

```mermaid
flowchart TD
    Q["User Prompt (en/hi/gu)"] --> SAN["Prompt Sanitizer & Rate Limit"]
    SAN --> ROUTER["Tool Selector (Allowlisted Read-Only Tools)"]
    ROUTER --> AUTHZ{"Enforce RBAC & Warehouse Scope"}
    AUTHZ -- Denied --> DENY["Localized 403 / Refusal"]
    AUTHZ -- Allowed --> TOOLS["Approved Service Read Tools (No Raw SQL)"]
    TOOLS --> DATA["Structured Authorized JSON + Source IDs"]
    DATA --> PROV{"Gemini Provider Configured?"}
    PROV -- Yes --> GEM["Minimized Grounded Summary (timeout-bounded)"]
    PROV -- No --> FALLBACK["Deterministic Local Summary (Clearly Labeled)"]
    GEM --> RESP["Response with Sources + AI Advisory Label"]
    FALLBACK --> RESP
```
