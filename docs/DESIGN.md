# Design Document — Inventory Reservation Engine (Legal)

> **Version:** 2.0 (Upgraded Production Platform Design)  
> **Stack:** Python 3.12 · FastAPI · SQLAlchemy 2.x · PostgreSQL 16 · Alembic · Redis 7 · Celery 5.4 · React · TypeScript · Vite · Tailwind CSS · Nginx · Prometheus · Grafana

---

## 1. Project Overview

The **Inventory Reservation Engine — Legal** manages shared corporate law firm assets (legal document folders, case file covers, printer cartridges, A4 paper, archive storage boxes, reference books, and office equipment). It guarantees **zero overselling** under concurrent load, **automatic expiry** of abandoned reservations, **durable idempotency**, **end-to-end auditability**, **role-based access control**, **real-time updates**, and **English (`en`), Hindi (`hi`), and Gujarati (`gu`)** localization across both backend and frontend.

## 2. Existing vs. Upgraded Architecture

- **Baseline (`e72a979`):** Synchronous FastAPI API, 3 tables (`inventory`, `orders`, `reservations`), row-level locking, Celery expiry worker, `en`/`hi`/`gu` backend localization, 75 Pytest tests.
- **Upgraded (`v2.0`):** Preserves the modular monolith and synchronous PostgreSQL locking core while adding authentication/RBAC, durable actor-scoped idempotency, bulk & optional partial reservations, extensions, categories/suppliers/products, inventory transaction ledger, notifications, reconciliation, transactional outbox, SSE real-time updates, Redis read-caching, Prometheus/Grafana observability, Nginx dual-API deployment, CI/CD security workflows, Locust load tests, and a full multilingual React dashboard.

## 3. Why PostgreSQL Is Authoritative (Never Redis)

- Redis Pub/Sub is fire-and-forget; Redis caching serves potentially stale read snapshots.
- Redis distributed locks (Redlock) cannot guarantee transactional rollback semantics across multi-row updates or survive split-brain failovers without fencing tokens.
- **PostgreSQL** provides ACID transactions, row-level `FOR UPDATE` locking, `CHECK` constraints, `UNIQUE` indexes, foreign keys, and point-in-time recovery. Every stock approval and mutation executes solely against locked PostgreSQL rows.

## 4. Functional Requirements Summary

- Product, category, supplier, and inventory management with soft deactivation and mandatory adjustment reasons.
- Order management with line items (`order_items`).
- Concurrency-safe single, bulk (all-or-nothing), and optional partial reservations.
- Full lifecycle: `ACTIVE` (pending) → `CONFIRMED`, `CANCELLED`, `EXPIRED`; bounded extensions while `ACTIVE`.
- Durable actor+operation scoped `Idempotency-Key` with SHA-256 canonical payload hash and configurable TTL retention (72h default).
- Immutable `inventory_transactions` ledger and append-only `audit_logs`.
- Threshold-based deduplicated notifications (message keys + params, localized on read).
- Scheduled and manual inventory reconciliation (read-only discrepancy report; never silently overwrites balances).
- Transactional outbox + Redis Pub/Sub + authenticated SSE live dashboard updates.
- JWT auth (Argon2id hashing, HttpOnly refresh cookie, CSRF protection), RBAC (`ADMIN`, `INVENTORY_MANAGER`, `STAFF`), Redis atomic rate limiting.
- Multilingual REST API & React UI (`en`, `hi`, `gu`) with zero hard-coded strings.

## 5. Non-Functional Requirements

- **Correctness:** Zero overselling; `0 <= reserved_stock <= total_stock` enforced in app and DB.
- **Durability:** Outbox ensures at-least-once event delivery after commit; idempotency keys survive API restarts.
- **Security:** OWASP Top 10 controls, deny-by-default authorization, secret redaction, strict CORS, CSP/security headers, non-root containers.
- **Availability:** Stateless multi-instance API behind Nginx, isolated migration container, graceful shutdowns, `/health` and `/ready` probes.
- **Observability:** Low-cardinality Prometheus metrics, provisioned Grafana dashboards, structured JSON logs with `request_id`.
- **Accessibility & UX:** Responsive light/dark UI, Devanagari & Gujarati font support, accessible contrast, reduced-motion support.

## 6. Reservation Lifecycle, Idempotency & Expiry

- See [`docs/CONCURRENCY.md`](CONCURRENCY.md) for lock ordering, retries, bulk/partial rules, and strategy comparison.
- See [`docs/diagrams/reservation_state_machine.md`](diagrams/reservation_state_machine.md) and [`docs/diagrams/idempotency_workflow.md`](diagrams/idempotency_workflow.md).
- **Idempotency retention:** Records expire after `IDEMPOTENCY_RETENTION_HOURS` (default `72` h). After retention cleanup, reusing an expired key is treated as a fresh operation (documented limitation).
- **Outbox delivery semantics:** At-least-once delivery; consumers must be idempotent using `event_id`.
- **Real-time event semantics:** SSE events are lightweight invalidation signals; authoritative quantities are always fetched via REST API.

## 7. Security & Authorization Design

- **Passwords:** Argon2id via `argon2-cffi`.
- **Tokens:** Short-lived JWT access token (`15` min default) validated on signature, allowed algorithm (`HS256`), `exp`, `sub`, `iss`, `aud`. Long-lived refresh token stored hashed in `refresh_tokens` and delivered via `HttpOnly`, `SameSite=Lax`, `Secure` (prod) cookie plus double-submit CSRF header check for refresh/logout.
- **Fail-closed rate limiting:** When Redis is unavailable, authentication and abuse-sensitive write endpoints return `503 SERVICE_UNAVAILABLE` rather than silently bypassing limits. Read caching degrades gracefully to PostgreSQL.
- **Localization:** Backend checks `Accept-Language` → authenticated user's `preferred_language` → `en` fallback.

## 8. Scalability, Failure Handling & Edge Cases

- Multiple stateless FastAPI instances behind Nginx upstream load balancing.
- Non-idempotent writes are never blindly retried by Nginx or frontend; retries reuse the exact same `Idempotency-Key`.
- Worker crash mid-batch rolls back only the uncommitted reservation transaction; subsequent Beat tick picks up remaining overdue rows.
- CSV exports neutralize formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixing with `'`).

## 9. Testing Strategy

- **Unit:** Validation, translator parity, auth/RBAC rules, CSV sanitizer, retry classifier, analytics formulas.
- **Integration (PostgreSQL + Redis):** Full CRUD, transactions, rollback, durable idempotency, bulk/partial/extend, ledger, reconciliation, notifications, outbox, cache invalidation.
- **Concurrency (Real PostgreSQL, multi-threaded):** 50/100 oversell test, 100/50×3 test, confirm vs expire, cancel vs expire, multi-worker expiry batch, overlapping bulk deterministic locking, stock adjustment vs reservation.
- **Security:** Invalid/expired JWT, inactive user, RBAC escalation rejection, login rate limiting, error sanitization, log redaction.
- **Frontend:** Vitest + React Testing Library + Playwright E2E flows.
- **Load:** Locust mixed read/write, burst reservation, idempotent replay, bulk traffic with post-test reconciliation.
