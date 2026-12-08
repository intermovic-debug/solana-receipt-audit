"""Compare a finalized Solana transaction with an expected token account and amount.

Python 3.10 or later. No packages or wallet needed. Try the public transaction
linked in Solana's payments documentation by running with --example.

The report describes the net token balance change in one transaction. Use
--reference with an order-specific public reference when one was included in
the transaction. The report leaves order fulfillment and deduplication to the
caller. CoinGecko's public MCP supplies token metadata by default.
"""

import argparse
from decimal import Decimal, InvalidOperation
import json
import re
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

from coingecko_market import token_metadata


RPC = "https://api.mainnet-beta.solana.com"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
BASE58 = r"[1-9A-HJ-NP-Za-km-z]"
EXAMPLE = (
    "3d2mQChCbqM5iogAN5PZw7KGZuVtQq3LbwU8hk55u4iUvYH1XJ7SQVQpWwoZj43MtthBqGBoqGBe9fn4Bo1VznjG",
    "FyZjrZRR1mccrVS6RsCtPKijmWsj3VpJjJiFfJ1cqEZW",
    "0.05",
)


def fetch_json(url, body=None, headers=None):
    request = Request(url, data=body, headers={"Accept": "application/json", **(headers or {})})
    with urlopen(request, timeout=12) as response:
        return json.load(response)


def finalized_transaction(signature):
    params = [signature, {"encoding": "jsonParsed", "commitment": "finalized", "maxSupportedTransactionVersion": 1}]
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getTransaction", "params": params})
    reply = fetch_json(RPC, body.encode(), {"Content-Type": "application/json"})
    if "error" in reply or reply.get("result") is None:
        raise ValueError("The RPC did not return a finalized transaction for this signature.")
    return reply["result"]


def check_transaction(tx, signature, recipient, mint, amount, reference, decimals):
    info = tx["transaction"]
    meta = tx["meta"]
    if info["signatures"][0] != signature or meta is None or "err" not in meta:
        raise ValueError("The RPC response is missing verification evidence.")
    if meta["err"] is not None:
        return {"status": "transaction_failed", "slot": tx["slot"]}

    keys = info["message"]["accountKeys"]
    account_keys = [value["pubkey"] for value in keys]
    if recipient not in account_keys:
        return {"status": "recipient_missing", "slot": tx["slot"]}
    if reference and not any(key["pubkey"] == reference and not key["writable"] for key in keys):
        return {"status": "reference_missing", "slot": tx["slot"]}
    index = account_keys.index(recipient)

    changes = []
    for field in ("preTokenBalances", "postTokenBalances"):
        rows = meta.get(field)
        if rows is None:
            raise ValueError("The transaction does not contain token balance records.")
        entry = next((row for row in rows if row["accountIndex"] == index and row["mint"] == mint), None)
        changes.append(entry["uiTokenAmount"] if entry else None)
    before, after = changes
    if after is None:
        return {"status": "mint_not_credited", "slot": tx["slot"]}
    if any(balance and balance["decimals"] != decimals for balance in changes):
        raise ValueError("Token decimals differ between the ledger and token metadata.")

    numerator, denominator = amount.as_integer_ratio()
    expected, remainder = divmod(numerator * 10**decimals, denominator)
    if remainder:
        raise ValueError(f"The expected amount exceeds the token's {decimals} decimal places.")
    credited = int(after["amount"]) - (int(before["amount"]) if before else 0)
    return {
        "status": "balance_match" if credited == expected else "amount_mismatch",
        "slot": tx["slot"],
        "block_time": tx.get("blockTime"),
        "expected_base_units": expected,
        "credited_base_units": credited,
        "reference_checked": bool(reference),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--signature", help="Transaction signature")
    parser.add_argument("--recipient", help="Receiving token account address")
    parser.add_argument("--amount", help="Expected credit in display units")
    parser.add_argument("--mint", default=USDC, help="Token mint address, defaults to Solana USDC")
    parser.add_argument("--reference", help="Order's read-only transaction reference, when available")
    parser.add_argument("--example", action="store_true", help="Run the public USDC example")
    args = parser.parse_args()
    if args.example:
        if args.signature or args.recipient or args.amount or args.reference or args.mint != USDC:
            parser.error("Run --example by itself.")
        args.signature, args.recipient, args.amount = EXAMPLE
    if not (args.amount and args.signature and args.recipient):
        parser.error("Provide --signature, --recipient and --amount, or use --example.")
    for value in (args.recipient, args.mint, args.reference):
        if value and not re.fullmatch(f"{BASE58}{{32,44}}", value):
            parser.error("Provide valid base58 account and mint addresses.")
    if not re.fullmatch(f"{BASE58}{{64,88}}", args.signature):
        parser.error("Provide a valid base58 transaction signature.")
    if not re.fullmatch(r"[0-9]{1,24}(\.[0-9]{1,24})?", args.amount):
        parser.error("Use a positive decimal amount, for example 0.05.")
    amount = Decimal(args.amount)
    if amount <= 0:
        parser.error("Use a positive decimal amount.")

    try:
        tx = finalized_transaction(args.signature)
        token = token_metadata(args.mint)
        result = check_transaction(tx, args.signature, args.recipient, args.mint, amount, args.reference, token["decimals"])
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, InvalidOperation) as exc:
        print(json.dumps({"status": "unavailable", "detail": str(exc)}))
        return 2

    result.update(signature=args.signature, recipient_token_account=args.recipient, mint=args.mint, token=token)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "balance_match" else 1


if __name__ == "__main__":
    sys.exit(main())
