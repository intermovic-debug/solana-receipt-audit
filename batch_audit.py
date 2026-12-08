"""Produce a read-only review queue from a CSV of expected Solana payments."""

import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation, localcontext
from functools import cache
import json
import re
from urllib.error import URLError

from coingecko_market import ATTRIBUTION, token_metadata
from solana_receipt_audit import BASE58, EXAMPLE, USDC, check_transaction, finalized_transaction


REQUIRED_FIELDS = {"order_id", "signature", "recipient", "mint", "amount"}
RPC_ERRORS = (URLError, TimeoutError, KeyError, TypeError, ValueError, InvalidOperation)


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not REQUIRED_FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("CSV requires order_id, signature, recipient, mint and amount columns.")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Column names must be unique.")
        if not (rows := [{key: (value or "").strip() for key, value in row.items() if key} for row in reader]):
            raise ValueError("The CSV contains no orders.")
        if any(not row["order_id"] for row in rows):
            raise ValueError("Each row needs a non-empty order ID.")
        if len({row["order_id"] for row in rows}) != len(rows):
            raise ValueError("Order IDs must be unique.")
        return rows


def receipt_key(row):
    return row["signature"], row["recipient"], row["mint"]


def verify_row(row, get_tx, get_token):
    signature, recipient, mint = receipt_key(row)
    reference = row.get("reference", "")
    if not re.fullmatch(f"{BASE58}{{64,88}}", signature):
        raise ValueError("Invalid transaction signature.")
    addresses = (recipient, mint, reference) if reference else (recipient, mint)
    if any(not re.fullmatch(f"{BASE58}{{32,44}}", address) for address in addresses):
        raise ValueError("Invalid token account, mint or reference.")
    if not re.fullmatch(r"[0-9]{1,24}(\.[0-9]{1,24})?", row["amount"]):
        raise ValueError("Use a positive decimal amount in token units.")
    expected = Decimal(row["amount"])
    if expected <= 0:
        raise ValueError("The expected amount must be positive.")

    tx = get_tx(signature)
    market = get_token(mint)
    evidence = check_transaction(tx, signature, recipient, mint, expected, reference, market["decimals"])
    report = {"status": evidence["status"], "evidence": evidence, "coingecko": market}
    if credited := evidence.get("credited_base_units"):
        with localcontext() as precision:
            precision.prec = 100
            receipt_amount = Decimal(credited).scaleb(-market["decimals"])
            report["net_tokens"] = format(receipt_amount, "f")
            price = Decimal(str(market.get("price_usd") or "NaN"))
            if price.is_finite() and price > 0:
                report["current_estimate_usd"] = f"{receipt_amount * price:.6f}"
    if evidence["status"] == "balance_match":
        report["status"] = "reference_and_balance_match" if reference else "review_reference_missing"
    return report


def audit(rows, get_tx=finalized_transaction, get_token=token_metadata):
    receipts = Counter(map(receipt_key, rows))
    references = Counter(row["reference"] for row in rows if row.get("reference"))
    get_tx, get_token = cache(get_tx), cache(get_token)
    results = []
    for row in rows:
        proof = {
            "order_id": row["order_id"],
            "expected_tokens": row["amount"],
            "transaction_url": f"https://explorer.solana.com/tx/{row['signature']}",
        }
        if receipts[receipt_key(row)] > 1:
            detail = {"status": "duplicate_receipt"}
        elif references[row.get("reference", "")] > 1:
            detail = {"status": "duplicate_reference"}
        else:
            try:
                detail = verify_row(row, get_tx, get_token)
            except RPC_ERRORS as error:
                detail = {"status": "review_unavailable", "reason": str(error)}
        results.append({**proof, **detail})
    return {"data_attribution": ATTRIBUTION, "checks": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    case = parser.add_mutually_exclusive_group(required=True)
    case.add_argument("--csv", help="CSV with order_id, signature, recipient, mint, amount and optional reference")
    case.add_argument("--example", choices=("balance", "short", "reuse"), help="Run a public example")
    cli = parser.parse_args()
    try:
        if cli.csv:
            rows = read_rows(cli.csv)
        else:
            signature, recipient, amount = EXAMPLE
            row = {"order_id": "DEMO-104", "signature": signature, "recipient": recipient, "mint": USDC,
                   "amount": "0.06" if cli.example == "short" else amount}
            rows = [row, {**row, "order_id": "DEMO-105"}] if cli.example == "reuse" else [row]
        report = audit(rows)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return 2 if any(check["status"] == "review_unavailable" for check in report["checks"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
