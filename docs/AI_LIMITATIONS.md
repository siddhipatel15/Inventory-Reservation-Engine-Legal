# AI Limitations & Responsible Use (V4.0)

1. **Advisory Only:** Anomaly flags, stockout risk scores, supplier risk scores, allocation proposals, and reorder suggestions never automatically modify stock, block users, terminate suppliers, or submit external purchase orders.
2. **Heuristic vs. Calibrated Probabilities:** `assess_stockout_risk()` explicitly returns `is_calibrated_probability=False`. Scores must not be interpreted as statistically calibrated probabilities.
3. **Insufficient Data Handling:** Suppliers with fewer than 3 completed orders return `INSUFFICIENT_DATA` / `UNKNOWN` rather than a low performance score.
4. **Simulation Scope:** The what-if engine is a discrete, isolated stochastic simulation of virtual inventory — not a physical real-time digital twin.
5. **External LLM Privacy:** Gemini integration remains optional (`ENABLE_AI_ASSISTANT=false` by default) and strictly read-only with no unrestricted SQL access. Never transmit confidential legal documents or client PII.
