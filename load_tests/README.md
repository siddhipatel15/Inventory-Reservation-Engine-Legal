# Locust Load Testing

Run against an isolated Docker Compose stack (never against production):

```bash
export LOAD_TEST_EMAIL="staff@firm.example.test"
export LOAD_TEST_PASSWORD="<your-test-password>"
locust -f load_tests/locustfile.py --host http://localhost:8080 --headless -u 50 -r 10 -t 60s --csv reports/performance/mixed
```

After every run, execute reconciliation to verify zero overselling:

```bash
python scripts/reconcile_inventory.py
```
