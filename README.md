# Solana Receipt Audit

Review a CSV of expected Solana payments against finalized transaction records. The agent queues payment discrepancies for review and puts source links beside the evidence.

## Run the demo

Use Python 3.10 or later. The public demo needs internet access and uses the standard library.

```sh
python batch_audit.py --csv examples/orders.csv
python batch_audit.py --example short
python batch_audit.py --example reuse
```

The example uses a [historical USDC transfer from the Solana developer documentation](https://solana.com/developers/docs/payments/interacting-with-solana). The first run reads a credit of 0.05 USDC. The second changes the expected amount to 0.06 USDC. The third attaches the same receipt to two example orders. The sample transfer has no order reference, so the balance match goes to manual review.

The CSV columns are `order_id`, `signature`, `recipient`, `mint`, `amount`, and optional `reference`. Use the receiving **token account** as `recipient` and use the actual mint address. When your checkout embeds a unique public reference, include it in the CSV. Keep a separate record of receipts settled in earlier batches if you use this report in production.

## How CoinGecko API is used

Each unique mint is looked up through the public [CoinGecko MCP](https://mcp.api.coingecko.com/). The agent verifies the returned mint and its decimals before comparing raw token balances. It also records a current USD estimate for nonzero credits with an available market price. The estimate carries its observation time and stays separate from the balance comparison. An optional CoinGecko key enables the corresponding REST endpoint. Export `CG_DEMO_API_KEY` or `CG_PRO_API_KEY` into your shell as shown in [.env.example](.env.example).

[Powered by CoinGecko API](https://www.coingecko.com/en/api/).

## How Solana is used

The agent reads Solana mainnet with `getTransaction` at `finalized` commitment. It checks the signature, transaction result, receiving token account, mint and exact pre/post balance delta. With a reference in the order, it checks for a matching read-only account in the transaction. The report marks reused receipts or references within the batch. It never signs transactions or releases orders automatically.

## Built during Long Tail

The previous single-receipt prototype supplied the ledger balance check. The batch agent, duplicate detection, reference review, official CoinGecko MCP client and USD snapshot, and the three-case demo were built on December 8, 2026.

## Demo results

The panels are rendered from saved CLI responses. The first two examples read the same public transaction with different expected amounts. The third is a local duplicate-order scenario based on that transaction.

![Finalized 0.05 USDC credit with a missing order reference](demo/balance.png)

![Expected 0.06 USDC and observed 0.05 USDC](demo/short.png)

![Two orders attempting to reuse the same receipt](demo/reuse.png)
