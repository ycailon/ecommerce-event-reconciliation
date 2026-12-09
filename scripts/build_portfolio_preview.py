"""Build or verify published SVGs using the actual dependency-free CLI demo.

Usage:
    python scripts/build_portfolio_preview.py --write
    python scripts/build_portfolio_preview.py --verify

No GitHub Actions, external APIs, paid services or plotting dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
EXAMPLES = ROOT / "examples"

STATUS = [
    ("matched", "Matched", "#4dc9a1"),
    ("amount_or_currency_mismatch", "Amount / currency mismatch", "#ed987d"),
    ("order_without_checkout", "Order without checkout event", "#f7c56a"),
    ("checkout_without_order", "Checkout without order", "#8ebefb"),
]
INGEST = [
    ("inserted", "Accepted", "#4dc9a1"),
    ("duplicate", "Duplicate replay", "#8ebefb"),
    ("suppressed_no_consent", "Consent-suppressed", "#f7c56a"),
]


def load_demo() -> dict:
    """Use the same CLI that a reviewer runs; no duplicate data logic."""
    with tempfile.TemporaryDirectory(prefix="ecommerce-portfolio-") as tmp:
        output = Path(tmp) / "reconciliation.json"
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src")
        subprocess.run(
            [sys.executable, "-m", "ecommerce_reconciliation.cli", "demo", "--out", str(output)],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(output.read_text(encoding="utf-8"))


def header(title: str, subtitle: str, width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title>',
        f'<desc id="desc">{escape(subtitle)}</desc>',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="22" fill="#0b1d2d"/>',
        f'<text x="32" y="45" font-family="Arial, sans-serif" font-size="25" '
        f'font-weight="700" fill="#ffffff">{escape(title)}</text>',
        f'<text x="32" y="72" font-family="Arial, sans-serif" font-size="14" '
        f'fill="#adc4cf">{escape(subtitle)}</text>',
    ]


def text(x: int, y: int, value: object, *, size: int = 15, color: str = "#d2e0e6", weight: int = 400) -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{escape(str(value))}</text>'
    )


def reconciliation_svg(report: dict) -> str:
    rows = report["reconciliation"]
    counts = Counter(row["status"] for row in rows)
    out = header(
        "Order-to-checkout reconciliation",
        "Independent synthetic demo  |  Latest accepted events per order",
        1040,
        480,
    )
    for idx, (key, label, color) in enumerate(STATUS):
        x = 32 + idx * 248
        out += [
            f'<rect x="{x}" y="101" width="231" height="105" rx="12" fill="#193244"/>',
            text(x + 18, 149, counts[key], size=38, color=color, weight=700),
            text(x + 18, 179, label, size=13),
        ]
    out += [text(32, 250, "Synthetic order", size=13, color="#93abb8", weight=700),
            text(230, 250, "Status", size=13, color="#93abb8", weight=700),
            text(650, 250, "Paid", size=13, color="#93abb8", weight=700),
            text(816, 250, "Checkout", size=13, color="#93abb8", weight=700)]
    for idx, row in enumerate(rows):
        y = 274 + idx * 49
        if idx % 2 == 0:
            out.append(f'<rect x="32" y="{y-20}" width="976" height="40" rx="7" fill="#142b3b"/>')
        status_color = next((col for key, _, col in STATUS if row["status"] == key), "#d2e0e6")
        def amount(prefix: str) -> str:
            cents = row[f"{prefix}_cents"]
            currency = row[f"{prefix}_currency"]
            return "—" if cents is None else f"{currency} {cents / 100:,.2f}"
        out += [
            text(43, y+4, row["order_id"], size=16, weight=700),
            text(230, y+4, row["status"].replace("_", " "), size=13, color=status_color),
            text(650, y+4, amount("paid"), size=14),
            text(816, y+4, amount("checkout"), size=14),
        ]
    out += [
        text(32, 449, "A missing checkout event may reflect withheld consent—not an operational checkout failure.", size=13),
        '</svg>',
    ]
    return "\n".join(out) + "\n"


def ingestion_svg(report: dict) -> str:
    counts = Counter(report["ingestion"])
    total = sum(report["ingestion"].values())
    out = header("Signed event ingestion", "Synthetic event stream  |  Outcome counts, not real customer traffic", 860, 365)
    out.append(text(32, 113, f"{total} signed deliveries processed", size=19, color="#ffffff", weight=700))
    total = max(total, 1)
    for idx, (key, label, color) in enumerate(INGEST):
        y = 146 + idx * 62
        count = counts[key]
        out += [
            text(32, y, label, size=15, weight=700),
            f'<rect x="240" y="{y-17}" width="515" height="22" rx="8" fill="#203b4b"/>',
            f'<rect x="240" y="{y-17}" width="{515*count/total:.1f}" height="22" rx="8" fill="{color}"/>',
            text(771, y, str(count), size=17, color=color, weight=700),
        ]
    out += [text(32, 338, "Suppressed analytics: audit outcome only, no event ID or checkout payload retained.", size=13), '</svg>']
    return "\n".join(out) + "\n"


def generate_artifacts() -> dict[Path, str]:
    report = load_demo()
    return {
        EXAMPLES / "demo_reconciliation_report.json": json.dumps(report, indent=2) + "\n",
        ASSETS / "reconciliation-overview.svg": reconciliation_svg(report),
        ASSETS / "ingestion-outcomes.svg": ingestion_svg(report),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Regenerate committed synthetic assets")
    mode.add_argument("--verify", action="store_true", help="Compare actual output with committed assets")
    args = parser.parse_args()
    artifacts = generate_artifacts()
    for path, expected in artifacts.items():
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
            print("Generated:", path.relative_to(ROOT))
        elif not path.exists() or path.read_text(encoding="utf-8") != expected:
            raise SystemExit(f"Outdated or missing published artifact: {path.relative_to(ROOT)}")
        else:
            print("Verified:", path.relative_to(ROOT))
    if args.verify:
        print("All synthetic portfolio assets match the current executable CLI demo.")


if __name__ == "__main__":
    main()
