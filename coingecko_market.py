"""Read mint metadata and USD prices from the official CoinGecko API."""

from datetime import datetime, timezone
import json
import os
from urllib.request import Request, urlopen


MCP = "https://mcp.api.coingecko.com/mcp"
ATTRIBUTION = "Powered by CoinGecko API — https://www.coingecko.com/en/api/"


def rpc_message(response, message_id):
    if response.headers.get_content_type() == "text/event-stream":
        events = (line[5:].strip() for line in response if line.startswith(b"data:"))
        for event in events:
            message = json.loads(event)
            if message.get("id") == message_id:
                return message
        raise ValueError("CoinGecko closed the stream before returning the requested result.")
    message = json.load(response)
    if message.get("id") != message_id:
        raise ValueError("CoinGecko returned an unrelated response.")
    return message


def mcp_request(headers, method, params=None, message_id=None):
    message = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        message["params"] = params
    if message_id is not None:
        message["id"] = message_id
    request = Request(MCP, json.dumps(message).encode(), headers=headers)
    with urlopen(request, timeout=20) as response:
        if message_id is None:
            return {}
        payload = rpc_message(response, message_id)
        if "error" in payload:
            raise ValueError(f"CoinGecko MCP returned error {payload['error'].get('code')}.")
        return payload["result"], response.headers.get("Mcp-Session-Id")


def lookup_via_mcp(mint):
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "User-Agent": "SolanaReceiptAudit/1.0",
    }
    initialized, session_id = mcp_request(headers, "initialize", {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "Solana Receipt Audit", "version": "1.0.0"},
    }, 1)
    headers["MCP-Protocol-Version"] = initialized["protocolVersion"]
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    mcp_request(headers, "notifications/initialized")

    code = (
        "async function run(client) {"
        f"const response = await client.onchain.networks.tokens.getAddress({json.dumps(mint)}, "
        "{ network: 'solana' }); "
        "const {address, symbol, decimals, price_usd} = response.data.attributes; "
        "return {address, symbol, decimals, price_usd}; }"
    )
    result, _ = mcp_request(headers, "tools/call", {
        "name": "execute",
        "arguments": {"code": code, "intent": "Reconcile a finalized public Solana payment."},
    }, 2)
    if result.get("isError"):
        raise ValueError("CoinGecko could not look up this Solana mint.")
    return json.loads(result["content"][0]["text"])["result"]


def token_metadata(mint):
    demo_key = os.environ.get("CG_DEMO_API_KEY")
    analyst_key = os.environ.get("CG_PRO_API_KEY")
    if demo_key or analyst_key:
        host = "pro-api.coingecko.com" if analyst_key else "api.coingecko.com"
        source = f"https://{host}/api/v3/onchain/networks/solana/tokens/{mint}"
        request = Request(source, headers={"Accept": "application/json"})
        header = "x-cg-pro-api-key" if analyst_key else "x-cg-demo-api-key"
        request.add_unredirected_header(header, analyst_key or demo_key)
        with urlopen(request, timeout=12) as response:
            token = json.load(response)["data"]["attributes"]
    else:
        source = MCP
        token = lookup_via_mcp(mint)

    if token.get("address") != mint:
        raise ValueError("CoinGecko returned a different mint address.")
    decimals = token["decimals"]
    if isinstance(decimals, bool) or not isinstance(decimals, int) or not 0 <= decimals <= 255:
        raise ValueError("CoinGecko returned invalid token precision.")
    return {
        "symbol": token["symbol"],
        "decimals": decimals,
        "price_usd": token.get("price_usd"),
        "snapshot_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "attribution": ATTRIBUTION,
    }
