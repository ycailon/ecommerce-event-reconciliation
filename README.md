# E-commerce Event Reconciliation

**Python · SQL · signed event ingestion · idempotency · consent-aware analytics · order reconciliation**

An independently built demonstration of how e-commerce event pipelines can prevent duplicate counts, flag order/checkout amount discrepancies, and produce a reviewable exception report. It's designed to show the engineering behind trustworthy order analytics—not just the dashboard.

> **Portfolio disclosure:** This is a standalone, **synthetic** proof of work, not a commissioned client deployment. It has no real shopper data, production Shopify webhook endpoint, validated BigQuery deployment, or customer performance metrics.

![Order reconciliation preview generated from the executable synthetic CLI demo](docs/assets/reconciliation-overview.svg)

[Case study](docs/case-study.md) · [Reconciliation report](examples/demo_reconciliation_report.json) · [Ingestion outcomes](docs/assets/ingestion-outcomes.svg) · [Local test guide](docs/local-testing.md) · [Security boundaries](docs/security-and-deployment.md)

## The business problem

One order can appear in an operational system, a checkout event stream, and a reporting warehouse. Retried webhooks, missing consent, and mismatched amounts can lead to competing counts or misleading dashboards.

This reference implementation provides a small, inspectable workflow to authenticate a signed payload, validate its schema, reject conflicting event replays, enforce checkout-analytics consent, and reconcile accepted order and checkout events. Missing checkout analytics **does not prove** that a checkout failed: the event may be absent because analytics consent was withheld.

```mermaid
flowchart LR
    A[Signed synthetic payload] --> B[HMAC SHA-256 verification]
    B --> C[Strict JSON, schema and timestamp checks]
    C --> D{Checkout analytics consent?}
    D -->|No| E[Suppress; record outcome only]
    D -->|Yes or operational order| F[Idempotent SQLite event store]
    F --> G[Latest order / checkout comparison]
    G --> H[JSON exceptions and SVG preview]
```

## Reproduce the example — no paid services

**Requirements:** Python 3.10+; the project uses the Python standard library only.

Linux / macOS, from the repository root:

```bash
PYTHONPATH=src python -m ecommerce_reconciliation.cli demo
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/build_portfolio_preview.py --verify
```

Windows PowerShell:

```powershell
$env:PYTHONPATH = 'src'
python -m ecommerce_reconciliation.cli demo
python -m unittest discover -s tests -v
python scripts/build_portfolio_preview.py --verify
```

The CLI writes `output/reconciliation.json` (ignored by Git). The verifier independently runs the same CLI in a temporary directory and checks that the three published assets match the current demo output. To intentionally regenerate the assets after changing synthetic input or processing rules:

```bash
python scripts/build_portfolio_preview.py --write
```

The [local testing guide](docs/local-testing.md) includes testing and troubleshooting details. No GitHub Actions workflow is required or configured.

## Verified synthetic example

| Outcome | Count | Explanation |
| --- | ---: | --- |
| Accepted signed events | 5 | Two accepted events each for `ORD001`/`ORD002`, one accepted operational event for `ORD003` |
| Duplicate replay | 1 | Repeated `evt_1` matches the original canonical payload |
| Consent-suppressed checkout event | 1 | `evt_6` is not stored as a commerce event and its ID is not retained in the audit table |
| Matched order | 1 | `ORD001`: both amounts USD 120.00 |
| Amount mismatch | 1 | `ORD002`: USD 50.00 paid vs USD 45.00 checkout |
| Order without checkout event | 1 | `ORD003`: checkout analytics suppressed due to missing consent |

All event IDs, orders, timestamps and amounts are fictional. See [input fixture](examples/synthetic_events.jsonl), [generated JSON report](examples/demo_reconciliation_report.json), and [chart](docs/assets/ingestion-outcomes.svg).

## Implemented controls

| Area | Local behavior |
| --- | --- |
| Authentication | HMAC SHA-256 comparison over the exact received bytes before JSON parsing |
| Validation | 32 KiB payload limit; strict field allowlist, nonnegative integer cents, three ASCII currency letters, explicit-timezone timestamps and no duplicate JSON object keys |
| Time precision | UTC normalization retaining microseconds; rejects finer-than-microsecond values rather than silently truncating them |
| Idempotency | Event-ID primary key; exact canonical replay accepted as a duplicate, contradictory reuse rejected |
| Consent | `checkout_completed` without analytics consent is not stored; its audit outcome has no event identifier |
| Persistence | Standard-library SQLite store and minimal ingestion outcome audit |
| Reconciliation | Latest accepted operational and checkout events per synthetic order, with amount, currency, and event-reference columns |
| Tests | Offline regression tests for authentication, consent, replay conflicts, timestamps, malformed JSON, persistence and reporting |

## Repository structure

```text
src/ecommerce_reconciliation/    # signed ingestion, SQLite state, local demo CLI
tests/                           # dependency-free unittest suite
examples/                        # fictional events and generated reconciliation JSON
scripts/                          # deterministic SVG and report verifier
docs/assets/                     # generated portfolio graphics
docs/                            # case study, test guide, production boundaries
sql/                             # illustrative BigQuery reconciliation query
dbt/                             # illustrative dbt staging design (not run)
```

## Engineering decisions and boundaries

- The canonical schema is deliberately **provider-neutral**; it is not an actual Shopify webhook body. Its HMAC algorithm is compatible with Shopify-style verification but real topic/header mapping requires implementation and testing.
- **Operational order events and behavioral checkout analytics have different purposes.** The local demo applies the consent rule to the latter; real use requires privacy/legal assessment.
- This project is an **offline prototype**. It does not include HTTP ingress, queue retries/dead-letter handling, rate limiting, production secrets, cloud IAM, cross-source identity attribution or monitoring.
- In real deployments, order/event identifiers can be personal data even without names or emails. The synthetic example is intentionally non-personal; no general compliance certification is claimed.
- The BigQuery SQL and dbt files illustrate a possible warehouse adaptation. They have not been executed in GCP or validated against a live source.

See [security/deployment notes](docs/security-and-deployment.md) and [full case study](docs/case-study.md).

## Example consulting deliverables

For an authorized e-commerce or SaaS engagement, the service could include: event-source inventory, signature and schema mapping, identity/consent contract, deterministic duplicate prevention, reconciliation exception reports, historical replay tests, and a handover runbook. The exact architecture, scope and fees would depend on the client's real systems.

**Author:** Ysmael A. Cailon · [GitHub portfolio](https://github.com/ycailon) · [MIT license](LICENSE)
