"""Render the recorded batch CLI output as three 16:9 demo panels."""

import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
BG = "#0B151D"
PANEL = "#14232D"
EDGE = "#2C414C"
TEXT = "#F0F6F9"
MUTED = "#AFC5CB"
MINT = "#7EE7BD"
AMBER = "#FFD295"
CURR = "#F5F8F6"


def font(size, style="normal"):
    names = {"normal": "segoeui.ttf", "bold": "segoeuib.ttf", "mono": "consola.ttf"}
    return ImageFont.truetype(str(FONT_DIR / names[style]), size)


def label(draw, xy, value, size=24, color=TEXT, style="normal"):
    draw.text(xy, value, font=font(size, style), fill=color, anchor="lt")


def panel(draw, xy):
    draw.rounded_rectangle(xy, radius=22, fill=PANEL, outline=EDGE, width=2)


CASES = {
    "balance": (
        "Check a real Solana receipt", "Finalized balance matches", "Manual review for the order reference",
        "The ledger records a 0.05 USDC credit to the expected token account.",
    ),
    "short": (
        "Spot an underpayment", "Amount mismatch", "The agent queues this order for review",
        "The same finalized receipt credits 0.05 USDC against an expected 0.06 USDC.",
    ),
    "reuse": (
        "Catch a reused receipt", "Duplicate receipt", "The agent flags both order IDs",
        "Two orders point to the same transaction, receiving account and mint.",
    ),
}


def render(case):
    report = json.loads((HERE / f"{case}.json").read_text(encoding="utf-8"))
    item = report["checks"][0]
    token = item.get("coingecko")
    title, status, action, description = CASES[case]
    image = Image.new("RGB", (1280, 720), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1280, 5), fill=MINT)
    label(draw, (54, 37), "SOLANA RECEIPT AUDIT", 20, MINT, "bold")
    label(draw, (54, 79), title, 53, TEXT, "bold")
    label(draw, (55, 156), description, 24, MUTED)

    panel(draw, (54, 220, 620, 565))
    panel(draw, (640, 220, 1226, 565))
    label(draw, (82, 249), "RECEIPT INPUT", 18, MINT, "bold")
    label(draw, (670, 249), "REVIEW RESULT", 18, MINT, "bold")
    order_ids = " and ".join(check["order_id"] for check in report["checks"])
    label(draw, (82, 296), order_ids, 37, TEXT, "bold")
    label(draw, (82, 354), "Expected credit", 20, MUTED)
    label(draw, (82, 390), f"{item['expected_tokens']} USDC", 42, CURR, "mono")
    signature = item["transaction_url"].rsplit("/", 1)[1]
    label(draw, (82, 476), "Public Solana transaction", 19, MUTED)
    label(draw, (82, 508), f"{signature[:16]}…{signature[-8:]}", 22, TEXT, "mono")
    label(draw, (670, 296), status, 36, MINT if case == "balance" else AMBER, "bold")
    label(draw, (670, 352), action, 24, TEXT)
    if token:
        label(draw, (670, 418), f"Observed credit  {item['net_tokens']} USDC", 24, CURR, "mono")
        label(draw, (670, 457), f"Live USD estimate  ${item['current_estimate_usd']}", 23, CURR, "mono")
        label(draw, (670, 502), f"Snapshot  {token['snapshot_utc']}", 18, MUTED, "mono")
    else:
        label(draw, (670, 418), "DEMO-104  duplicate_receipt", 22, CURR, "mono")
        label(draw, (670, 460), "DEMO-105  duplicate_receipt", 22, CURR, "mono")
        label(draw, (670, 507), "Review happens before network calls.", 20, MUTED)

    label(draw, (55, 603), f"python batch_audit.py --example {case}", 23, TEXT, "mono")
    label(draw, (55, 665), "Powered by CoinGecko API  ·  coingecko.com/en/api", 18, MUTED)
    label(draw, (856, 665), "Recorded CLI output  ·  Solana mainnet", 18, MUTED)
    image.save(HERE / f"{case}.png")


for name in CASES:
    render(name)
