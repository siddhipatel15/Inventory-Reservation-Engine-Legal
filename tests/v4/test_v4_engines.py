"""Unit tests for V4.0 pure-Python engines, security controls, and state machines."""

from __future__ import annotations

from decimal import Decimal

from app.ai.allocation import WarehouseCandidate, recommend_warehouse_allocation
from app.ai.anomaly_detection import detect_anomalies_iqr, detect_anomalies_zscore
from app.ai.stockout_risk import StockoutRiskInput, assess_stockout_risk
from app.ai.supplier_risk import SupplierRiskInput, evaluate_supplier_risk
from app.automation.engine import evaluate_conditions, validate_workflow_definition
from app.integrations.security import (
    generate_api_key,
    sign_webhook_payload,
    validate_webhook_url,
    verify_api_key_hash,
    verify_webhook_signature,
)
from app.resilience.circuit_breaker import CircuitBreaker
from app.security.audit_integrity import (
    GENESIS_HASH,
    compute_audit_record_hash,
    verify_audit_chain,
)
from app.security.mfa import (
    compute_totp,
    decrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp_with_replay_guard,
    xor_encrypt_secret,
)
from app.services.asset_service import is_valid_asset_transition
from app.services.budget_service import compute_remaining_budget
from app.simulation.engine import SimulationParams, run_what_if_simulation


def test_budget_decimal_precision() -> None:
    assert compute_remaining_budget(
        Decimal("10000.00"), Decimal("2500.25"), Decimal("1499.75")
    ) == Decimal("6000.00")


def test_asset_lifecycle_transitions() -> None:
    assert is_valid_asset_transition("REGISTERED", "AVAILABLE")
    assert is_valid_asset_transition("AVAILABLE", "ASSIGNED")
    assert not is_valid_asset_transition("DISPOSED", "AVAILABLE")
    assert not is_valid_asset_transition("REGISTERED", "DISPOSED")


def test_anomaly_detection_zscore_and_iqr() -> None:
    series = [10.0, 11.0, 10.5, 9.5, 10.2, 9.8, 10.1, 45.0]
    z_findings = detect_anomalies_zscore(series, threshold=2.0)
    iqr_findings = detect_anomalies_iqr(series, factor=1.5)
    assert any(f.value == 45.0 for f in z_findings)
    assert any(f.value == 45.0 for f in iqr_findings)


def test_stockout_risk_is_explicitly_heuristic() -> None:
    res = assess_stockout_risk(
        StockoutRiskInput(
            available_quantity=5,
            incoming_quantity=0,
            safety_stock=10,
            daily_demand_forecast=4.0,
            lead_time_days=5,
        )
    )
    assert res.is_calibrated_probability is False
    assert res.risk_level in {"HIGH", "CRITICAL"}
    assert res.expected_shortage_quantity > 0


def test_warehouse_allocation_protects_safety_stock() -> None:
    cands = [
        WarehouseCandidate("w1", "WH-A", available_quantity=15, safety_stock=10, unit_shipping_cost=2.0, delivery_days=1),
        WarehouseCandidate("w2", "WH-B", available_quantity=30, safety_stock=5, unit_shipping_cost=3.0, delivery_days=2),
    ]
    plan = recommend_warehouse_allocation(cands, requested_quantity=12, protect_safety_stock=True)
    assert plan.allocated_quantity == 12
    assert plan.is_split is True
    assert plan.lines[0].warehouse_code == "WH-A"
    assert plan.lines[0].quantity == 5
    assert plan.lines[1].warehouse_code == "WH-B"
    assert plan.lines[1].quantity == 7


def test_supplier_risk_insufficient_data_guard() -> None:
    res = evaluate_supplier_risk(SupplierRiskInput(2, 0.5, 0.1, 0.1, 5.0))
    assert res.status == "INSUFFICIENT_DATA"
    assert res.risk_score is None
    assert res.risk_level == "UNKNOWN"


def test_simulation_reproducible_and_isolated() -> None:
    params = SimulationParams(duration_days=20, starting_stock=80, random_seed=123)
    r1 = run_what_if_simulation(params)
    r2 = run_what_if_simulation(params)
    assert r1["is_isolated_simulation"] is True
    assert r1["daily_stock_trajectory"] == r2["daily_stock_trajectory"]


def test_workflow_allowlist_and_cycle_detection() -> None:
    valid = {
        "trigger": "inventory.low_stock",
        "conditions": [{"field": "available", "operator": "lt", "value": 10}],
        "actions": [{"type": "notify.in_app"}],
    }
    assert validate_workflow_definition(valid) == []
    assert evaluate_conditions(valid["conditions"], {"available": 4}) is True
    assert evaluate_conditions(valid["conditions"], {"available": 12}) is False

    bad = {
        "trigger": "inventory.low_stock",
        "actions": [{"type": "exec.shell"}],
        "edges": {"a": ["b"], "b": ["a"]},
    }
    errs = validate_workflow_definition(bad)
    assert len(errs) >= 2


def test_webhook_ssrf_and_hmac_and_api_key() -> None:
    assert validate_webhook_url("https://hooks.example.com/events")[0] is True
    assert validate_webhook_url("http://169.254.169.254/latest/meta-data/")[0] is False
    assert validate_webhook_url("https://127.0.0.1/hook")[0] is False
    assert validate_webhook_url("https://10.0.0.5/hook")[0] is False
    assert validate_webhook_url("http://example.com/hook")[0] is False

    raw, prefix, khash = generate_api_key()
    assert raw.startswith(prefix)
    assert verify_api_key_hash(raw, khash) is True
    assert verify_api_key_hash("lv_wrong", khash) is False

    ts, sig = sign_webhook_payload("whsec_test", b'{"ok":true}', timestamp=1_700_000_000)
    assert verify_webhook_signature("whsec_test", b'{"ok":true}', timestamp=ts, signature=sig, tolerance_seconds=9999999999) is True
    assert verify_webhook_signature("whsec_other", b'{"ok":true}', timestamp=ts, signature=sig, tolerance_seconds=9999999999) is False


def test_mfa_totp_and_replay_guard() -> None:
    secret = generate_totp_secret()
    enc = xor_encrypt_secret(secret, "test-key")
    assert decrypt_secret(enc, "test-key") == secret
    codes = generate_recovery_codes(4)
    assert len(codes) == 4

    now_ts = 1_700_000_010
    ctr = now_ts // 30
    code = compute_totp(secret, counter=ctr)
    ok1, used_ctr = verify_totp_with_replay_guard(secret, code, now_timestamp=now_ts)
    assert ok1 is True and used_ctr == ctr
    ok2, _ = verify_totp_with_replay_guard(secret, code, last_accepted_counter=used_ctr, now_timestamp=now_ts)
    assert ok2 is False


def test_audit_hash_chain_tamper_detection() -> None:
    p1 = {"action": "budget.created"}
    h1 = compute_audit_record_hash(chain_id="c1", seq_number=1, prev_hash=GENESIS_HASH, payload_summary=p1)
    p2 = {"action": "asset.assigned"}
    h2 = compute_audit_record_hash(chain_id="c1", seq_number=2, prev_hash=h1, payload_summary=p2)
    chain = [
        {"chain_id": "c1", "seq_number": 1, "prev_hash": GENESIS_HASH, "record_hash": h1, "payload_summary": p1},
        {"chain_id": "c1", "seq_number": 2, "prev_hash": h1, "record_hash": h2, "payload_summary": p2},
    ]
    assert verify_audit_chain(chain)["valid"] is True
    chain[1]["payload_summary"] = {"action": "tampered"}
    assert verify_audit_chain(chain)["valid"] is False


def test_circuit_breaker_lifecycle() -> None:
    cb = CircuitBreaker(name="gemini", failure_threshold=2, recovery_timeout_seconds=10.0)
    assert cb.allow_request(now=0.0) is True
    cb.record_failure(now=1.0)
    assert cb.state == "CLOSED"
    cb.record_failure(now=2.0)
    assert cb.state == "OPEN"
    assert cb.allow_request(now=5.0) is False
    assert cb.allow_request(now=15.0) is True
    assert cb.state == "HALF_OPEN"
    cb.record_success()
    assert cb.state == "CLOSED"
