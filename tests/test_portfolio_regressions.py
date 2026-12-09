"""Privacy, validation, precision, and reconciliation edge-case regressions."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ecommerce_reconciliation.pipeline import EventStore, ValidationError, sign_webhook, verify_webhook

SECRET = "synthetic-regression-secret"
BASE = {
    "event_id": "evt_precision",
    "event_type": "order_paid",
    "order_id": "SYNTH001",
    "amount_cents": 1250,
    "currency": "USD",
    "occurred_at": "2026-10-10T12:00:00.100000Z",
    "analytics_consent": False,
}


def send(store, event):
    raw = json.dumps(event, separators=(",", ":")).encode("utf-8")
    return store.ingest_signed(raw, sign_webhook(raw, SECRET), SECRET)


class ReconciliationSafetyTests(unittest.TestCase):
    def setUp(self):
        self.store = EventStore()

    def tearDown(self):
        self.store.close()

    def test_consent_suppressed_event_retains_no_event_identifier(self):
        row = {**BASE, "event_id": "withheld_analytics_100", "event_type": "checkout_completed"}
        self.assertEqual(send(self.store, row), "suppressed_no_consent")
        audit = self.store.db.execute(
            "SELECT event_id, outcome FROM ingestion_audit ORDER BY id"
        ).fetchall()
        self.assertEqual(len(audit), 1)
        self.assertIsNone(audit[0]["event_id"])
        self.assertEqual(audit[0]["outcome"], "suppressed_no_consent")
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM commerce_events").fetchone()[0], 0)

    def test_event_id_conflict_on_fractional_second_change(self):
        self.assertEqual(send(self.store, BASE), "inserted")
        changed = {**BASE, "occurred_at": "2026-10-10T12:00:00.900000Z"}
        with self.assertRaisesRegex(ValidationError, "reused"):
            send(self.store, changed)

    def test_submicrosecond_precision_is_explicitly_rejected(self):
        # Python's datetime parser truncates >6 fractional digits by default.
        with self.assertRaisesRegex(ValidationError, "microsecond precision"):
            send(self.store, {**BASE, "occurred_at": "2026-10-10T12:00:00.1000001Z"})

    def test_non_ascii_currency_rejected(self):
        with self.assertRaisesRegex(ValidationError, "currency"):
            send(self.store, {**BASE, "currency": "ÅBC"})

    def test_timezone_equivalent_instant_is_idempotent(self):
        self.assertEqual(send(self.store, BASE), "inserted")
        equivalent = {**BASE, "occurred_at": "2026-10-10T20:00:00.100000+08:00"}
        self.assertEqual(send(self.store, equivalent), "duplicate")

    def test_array_or_dict_event_type_returns_validation_error(self):
        for value in ([], ["order_paid"], {"name": "order_paid"}, None, 5):
            with self.subTest(value=value), self.assertRaisesRegex(ValidationError, "event type"):
                send(self.store, {**BASE, "event_type": value})

    def test_duplicate_json_object_keys_rejected_before_storage(self):
        raw = (
            b'{"event_id":"evt_A","event_id":"evt_B","event_type":"order_paid",'
            b'"order_id":"SYNTH001","amount_cents":100,"currency":"USD",'
            b'"occurred_at":"2026-10-10T12:00:00Z","analytics_consent":false}'
        )
        with self.assertRaisesRegex(ValidationError, "duplicate JSON key"):
            self.store.ingest_signed(raw, sign_webhook(raw, SECRET), SECRET)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM commerce_events").fetchone()[0], 0)

    def test_reconciliation_reports_currencies_and_synthetic_event_references(self):
        self.assertEqual(send(self.store, BASE), "inserted")
        checkout = {
            **BASE, "event_id": "evt_checkout", "event_type": "checkout_completed",
            "currency": "PHP", "analytics_consent": True,
        }
        self.assertEqual(send(self.store, checkout), "inserted")
        report = self.store.reconciliation()
        self.assertEqual(len(report), 1)
        row = report[0]
        self.assertEqual(row["status"], "amount_or_currency_mismatch")
        self.assertEqual(row["paid_currency"], "USD")
        self.assertEqual(row["checkout_currency"], "PHP")
        self.assertEqual(row["paid_event_id"], "evt_precision")
        self.assertEqual(row["checkout_event_id"], "evt_checkout")

    def test_checkout_without_operational_order(self):
        checkout = {**BASE, "event_id": "checkout_only", "event_type": "checkout_completed", "analytics_consent": True}
        self.assertEqual(send(self.store, checkout), "inserted")
        result = self.store.reconciliation()[0]
        self.assertEqual(result["status"], "checkout_without_order")
        self.assertIsNone(result["paid_currency"])
        self.assertEqual(result["checkout_currency"], "USD")

    def test_authentication_rejects_non_string_signature_without_crashing(self):
        body = json.dumps(BASE).encode()
        for signature in (None, [], 123, {"header": "x"}):
            with self.subTest(signature=signature):
                self.assertFalse(verify_webhook(body, signature, SECRET))

    def test_size_limit_rejects_excess_payload(self):
        raw = b' ' * 33000
        with self.assertRaisesRegex(ValidationError, "32 KiB"):
            self.store.ingest_signed(raw, sign_webhook(raw, SECRET), SECRET)

    def test_database_reopen_preserves_synthetic_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.sqlite"
            first = EventStore(path)
            send(first, BASE)
            first.close()
            second = EventStore(path)
            try:
                self.assertEqual(second.reconciliation()[0]["status"], "order_without_checkout")
                self.assertEqual(send(second, BASE), "duplicate")
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
