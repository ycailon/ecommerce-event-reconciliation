# Local-only verification and maintenance

This project deliberately uses **no GitHub Actions**, cloud runner or paid service. The local engine and test suite have **zero third-party Python dependencies**.

## Linux / macOS

From the repository root with Python 3.10+:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m ecommerce_reconciliation.cli demo
python scripts/build_portfolio_preview.py --verify
python -m compileall -q src tests scripts
```

## Windows PowerShell

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m ecommerce_reconciliation.cli demo
python scripts/build_portfolio_preview.py --verify
python -m compileall -q src tests scripts
```

The demo creates `output/reconciliation.json` (gitignored). The verifier calls that same executable CLI inside a temporary directory, then checks all three committed artifacts:

- `examples/demo_reconciliation_report.json`
- `docs/assets/reconciliation-overview.svg`
- `docs/assets/ingestion-outcomes.svg`

After a **deliberate change** to the source fixture or business rules, regenerate the artifacts:

```bash
python scripts/build_portfolio_preview.py --write
```

Review the changes and rerun the tests before publishing. Do not regenerate merely to conceal a failing verification.

## Expected demo outcomes

For the committed seven-delivery synthetic sample: 5 accepted events, 1 duplicate replay, 1 consent suppression. Reconciliation returns 1 matched order, 1 mismatched amount, 1 operational order without an accepted checkout analytics event.

## Boundaries of local verification

The tests exercise the Python reference implementation and SQLite, not live Shopify webhook delivery, real analytics consent lawfulness, BigQuery execution, Cloud Run ingress, cloud IAM, queue/replay operations or load-testing. The illustrative SQL/dbt files are **not runtime-validated**. Python compilation does not replace a third-party linter or security review.
