# Published repository — maintenance notes

This repository is **already public** at <https://github.com/ycailon/ecommerce-event-reconciliation>. The former instructions for creating a new, empty repository were obsolete and have been replaced.

## Safe workflow

1. Create a feature branch from `main`.
2. Change only intended files; keep sample records and demo credentials synthetic.
3. Follow the commands in [local testing](docs/local-testing.md): run the unittest suite, compile Python, and verify synthetic SVG/JSON artifacts.
4. Regenerate the artifacts using `python scripts/build_portfolio_preview.py --write` only if demo logic or fixtures intentionally change.
5. Open a pull request, review its changes, and merge only after local verification.
6. Publish links and status accurately. This is a local prototype, **not** an actual Shopify/GCP/BigQuery deployment.

This project does not require GitHub Actions, a credit card, a paid hosting service, or a GCP account.

The repository's **About** description/topic tags must be updated through GitHub settings when the connected tool cannot edit them.
