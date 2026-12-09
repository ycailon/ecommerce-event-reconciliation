"""Provider-neutral commerce events with Shopify-compatible webhook HMAC verification.

This is a local reference implementation, not a deployed Cloud Run endpoint.
Payloads contain intentionally non-personal synthetic event fields only.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

EVENT_TYPES = {"order_paid", "checkout_completed"}
FIELDS = {"event_id", "event_type", "order_id", "amount_cents", "currency", "occurred_at", "analytics_consent"}


class ValidationError(ValueError):
    """Invalid signature, payload, or contradictory event identifier."""


def sign_webhook(body: bytes, secret: str) -> str:
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode("ascii")


def verify_webhook(body: bytes, header: str, secret: str) -> bool:
    if not isinstance(body, bytes) or not body:
        return False
    if not isinstance(header, str) or not header.strip():
        return False
    if not isinstance(secret, str) or not secret:
        return False
    return hmac.compare_digest(sign_webhook(body, secret), header.strip())


def _timestamp(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("occurred_at must be an ISO 8601 timestamp")
    # Reject fractions that cannot be represented exactly by datetime.
    # Otherwise two distinct signed nanosecond timestamps may hash identically.
    fractional = re.search(r"\.([0-9]+)(?=Z|[+-][0-9]{2}:[0-9]{2}$)", value)
    if fractional and len(fractional.group(1)) > 6:
        raise ValidationError("occurred_at exceeds microsecond precision")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError("invalid occurred_at") from exc
    if dt.tzinfo is None:
        raise ValidationError("occurred_at must have an explicit timezone")
    dt = dt.astimezone(timezone.utc)
    if dt > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValidationError("future event timestamp is not allowed")
    # Keep microsecond precision so distinct signed payloads cannot collapse
    # to the same fingerprint simply because they share the same second.
    return dt.isoformat(timespec="microseconds")


def _no_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def validate(body: bytes) -> dict[str, Any]:
    if len(body) > 32_768:
        raise ValidationError("payload exceeds 32 KiB limit")
    try:
        data = json.loads(body, object_pairs_hook=_no_duplicate_json_keys)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValidationError("invalid JSON") from exc
    if not isinstance(data, dict):
        raise ValidationError("expected JSON object")
    if set(data) != FIELDS:
        raise ValidationError("missing or unexpected fields")
    for field in ("event_id", "order_id"):
        val = data[field]
        if not isinstance(val, str) or not 1 <= len(val) <= 100 or not all(c.isalnum() or c in "-_" for c in val):
            raise ValidationError(f"invalid {field}")
    if not isinstance(data["event_type"], str) or data["event_type"] not in EVENT_TYPES:
        raise ValidationError("unrecognized event type")
    if type(data["amount_cents"]) is not int or not 0 <= data["amount_cents"] <= 10**10:
        raise ValidationError("amount_cents must be a nonnegative integer")
    if not isinstance(data["currency"], str) or not re.fullmatch(r"[A-Za-z]{3}", data["currency"]):
        raise ValidationError("invalid ISO currency code")
    if type(data["analytics_consent"]) is not bool:
        raise ValidationError("analytics_consent must be boolean")
    data["currency"] = data["currency"].upper()
    data["occurred_at"] = _timestamp(data["occurred_at"])
    return data


class EventStore:
    def __init__(self, path: str | Path = ":memory:"):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS commerce_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                order_id TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                currency TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                canonical_sha256 TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_event_order ON commerce_events(order_id, event_type);
            CREATE TABLE IF NOT EXISTS ingestion_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT,
                outcome TEXT NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.db.commit()

    def ingest_signed(self, body: bytes, signature: str, secret: str) -> str:
        # Verify before parsing, logging, or persisting untrusted data.
        if not verify_webhook(body, signature, secret):
            self._audit(None, "rejected_signature")
            raise ValidationError("webhook signature verification failed")
        data = validate(body)
        event_id = data["event_id"]
        # Browser-side analytics events require explicit consent. Operational orders
        # are a separate source with a distinct operational purpose.
        if data["event_type"] == "checkout_completed" and not data["analytics_consent"]:
            # Avoid retaining identifiers from non-consented analytics events.
            self._audit(None, "suppressed_no_consent")
            return "suppressed_no_consent"

        # The consent flag is intentionally not stored: no raw payload or personal data.
        payload = {key: value for key, value in data.items() if key != "analytics_consent"}
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with self.db:
            existing = self.db.execute("SELECT canonical_sha256 FROM commerce_events WHERE event_id=?", (event_id,)).fetchone()
            if existing is not None:
                if existing["canonical_sha256"] != fingerprint:
                    self._audit(event_id, "event_id_conflict")
                    raise ValidationError("event ID reused with different content")
                self._audit(event_id, "duplicate")
                return "duplicate"
            self.db.execute("""
                INSERT INTO commerce_events(event_id, event_type, order_id, amount_cents,
                    currency, occurred_at, canonical_sha256)
                VALUES (:event_id, :event_type, :order_id, :amount_cents, :currency,
                    :occurred_at, :canonical_sha256)
            """, {**payload, "canonical_sha256": fingerprint})
            self._audit(event_id, "inserted")
        return "inserted"

    def _audit(self, event_id: str | None, outcome: str) -> None:
        self.db.execute("INSERT INTO ingestion_audit(event_id, outcome) VALUES (?, ?)", (event_id, outcome))
        self.db.commit()

    def reconciliation(self) -> list[dict[str, Any]]:
        """Compare latest synthetic operational order and consented checkout events."""
        rows = self.db.execute("""
            SELECT order_id, event_type, amount_cents, currency, occurred_at, event_id
            FROM commerce_events ORDER BY occurred_at DESC, event_id DESC
        """).fetchall()
        order_map: dict[str, dict[str, sqlite3.Row]] = {}
        for row in rows:
            order_map.setdefault(row["order_id"], {}).setdefault(row["event_type"], row)
        output = []
        for order_id, events in sorted(order_map.items()):
            paid, checkout = events.get("order_paid"), events.get("checkout_completed")
            if not paid:
                status = "checkout_without_order"
            elif not checkout:
                status = "order_without_checkout"
            elif (paid["currency"], paid["amount_cents"]) != (checkout["currency"], checkout["amount_cents"]):
                status = "amount_or_currency_mismatch"
            else:
                status = "matched"
            output.append({
                "order_id": order_id,
                "status": status,
                "paid_cents": paid["amount_cents"] if paid else None,
                "paid_currency": paid["currency"] if paid else None,
                "paid_event_id": paid["event_id"] if paid else None,
                "checkout_cents": checkout["amount_cents"] if checkout else None,
                "checkout_currency": checkout["currency"] if checkout else None,
                "checkout_event_id": checkout["event_id"] if checkout else None,
            })
        return output

    def close(self) -> None:
        self.db.close()
