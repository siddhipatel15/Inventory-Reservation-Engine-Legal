# Localization Guide (`en`, `hi`, `gu`)

- **Backend catalogs:** `app/i18n/locales/{en,hi,gu}.json` — **88 keys** each, verified exact key parity.
- **Frontend catalogs:** `frontend/src/locales/{en,hi,gu}/translation.json` — **180 keys** each, verified exact key parity.
- **Negotiation order:** `Accept-Language` header (with `q=` weights and regional variants such as `hi-IN`, `gu-IN`, `en-US`) → authenticated user's `preferred_language` → English (`en`) fallback.
- **Machine-readable codes:** API `code` values (`INSUFFICIENT_STOCK`, `RESERVATION_EXPIRED`, etc.) and DB enum strings (`ACTIVE`, `CONFIRMED`, etc.) are never translated.
- **Typography:** Frontend loads `Inter`, `Noto Sans Devanagari`, and `Noto Sans Gujarati` for clean Latin, Hindi, and Gujarati script rendering.
- **Human review note:** All Hindi and Gujarati translations should be reviewed by a native speaker for firm-specific legal terminology prior to production rollout.
