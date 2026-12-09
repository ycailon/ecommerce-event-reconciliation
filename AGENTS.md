# Engineering Notes for Coding Agents

- Maintain this file when behavior, interfaces or assumptions change.
- Never claim this demo implements actual Shopify, Cloud Run, or BigQuery production integration. Local code and optional warehouse design examples are separate.
- Do not add customer data, access tokens, secrets, or scraped private information.
- Keep input validation explicit and tests offline, repeatable and dependency-light.
- Preserve operational `order_paid` vs consented `checkout_completed` separation.
- For changes, describe assumptions, security effects, acceptance tests, and any unverified behavior.
- SQL preference: lowercase clauses, leading commas on subsequent selected columns, clear CTE boundaries.
- Before checkpoint: run `PYTHONPATH=src python -m unittest discover -s tests -v` and update README as needed.

## Initial checkpoint
- Python stdlib implementation; verified offline synthetic fixtures.
- BigQuery/dbt files are illustrative and not deployment validated.

## Portfolio reliability checkpoint (December 2026)
- Consent-suppressed `checkout_completed` events must not persist their event ID in `ingestion_audit`; retain outcome counters only.
- Normalize timestamps to UTC **without losing microsecond precision**. If the input provides finer precision, reject it instead of hashing a truncated timestamp.
- Reject duplicate JSON object keys and malformed event types with `ValidationError` rather than letting an unexpected Python type error propagate.
- Use only ASCII three-letter currency codes; validate signature header types before comparing HMAC signatures.
- Report the accepted paid and checkout amounts, currencies, and event references with reconciliation status; the returned IDs are synthetic here and require privacy controls if real.
- The CLI and `scripts/build_portfolio_preview.py` share the same executable pipeline. Generated JSON and SVG artifacts are checked with `--verify`, and `--write` is for intentional regeneration.
- The standard-library unittest suite is the only automated test runner; GitHub Actions must not be added without explicit new approval.
- BigQuery/dbt examples remain illustrative and must not be presented as tested GCP integrations.
