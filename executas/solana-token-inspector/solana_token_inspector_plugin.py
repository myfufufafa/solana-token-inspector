#!/usr/bin/env python3
"""solana-token-inspector — Anna Executa plugin (Python, stdlib only).

One tool: ``inspect_token``.

Given a Solana SPL Token mint address, it fetches the on-chain mint account
from the PUBLIC Solana mainnet-beta JSON-RPC endpoint
(https://api.mainnet-beta.solana.com — no API key, no account) and returns:

* supply (raw + human-readable), decimals
* mint authority / freeze authority (address or null when revoked)
* which token program owns the mint (SPL Token vs Token-2022)
* deterministic risk flags derived from the authorities above

No user data is stored. No API key is used. All network I/O is a plain
HTTPS POST to the public RPC endpoint. The plain-language explanation is
NOT produced here — the app bundle asks the host LLM (``anna.llm.complete``)
to explain these facts, so this plugin works fully offline-testable and
needs no model access of its own.

Wire protocol: JSON-RPC 2.0 over stdio. Methods handled: ``describe``,
``health``, ``invoke`` (``params.tool`` + ``params.arguments``) and
``initialize`` (v1/v2 tolerant; this plugin declares NO sampling capability
because it never calls the host LLM itself).
"""

import base64
import json
import struct
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

VERSION = "0.1.0"
# Public Solana JSON-RPC endpoints — no API key on either. The official
# endpoint rate-limits bursts; publicnode is the fallback when it does.
RPC_URLS = [
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
]
RPC_URL = RPC_URLS[0]
RPC_TIMEOUT_S = 10

TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(_B58_ALPHABET)}

MANIFEST = {
    "name": "tool-dev-solana-token-inspector",
    "display_name": "Solana Token Inspector",
    "version": VERSION,
    "description": (
        "Inspect any Solana SPL Token mint: supply, decimals, mint/freeze "
        "authority, and deterministic risk flags — from the public Solana "
        "RPC, no API key."
    ),
    "author": "sendy (Anna Founding Builder Challenge 2026)",
    "tools": [
        {
            "name": "inspect_token",
            "description": (
                "Fetch on-chain facts for a Solana token mint address: "
                "supply, decimals, mint authority, freeze authority, token "
                "program, and risk flags."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "mint": {
                        "type": "string",
                        "description": "Base58 Solana mint address, e.g. the USDC mint.",
                    }
                },
                "required": ["mint"],
                "additionalProperties": False,
            },
        },
        {
            "name": "ping",
            "description": "Smoke-test method.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    ],
}


# ---------------------------------------------------------------------------
# Pure helpers (unit-testable, no I/O)
# ---------------------------------------------------------------------------

def b58decode(text: str) -> bytes:
    """Decode a base58 string to bytes. Raises ValueError on bad input."""
    if not isinstance(text, str) or not text:
        raise ValueError("address must be a non-empty base58 string")
    num = 0
    for ch in text:
        idx = _B58_INDEX.get(ch)
        if idx is None:
            raise ValueError(f"invalid base58 character: {ch!r}")
        num = num * 58 + idx
    # Leading '1's are leading zero bytes.
    pad = 0
    for ch in text:
        if ch == "1":
            pad += 1
        else:
            break
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return b"\x00" * pad + raw


def is_valid_pubkey(text: str) -> bool:
    """True when `text` is a base58-encoded 32-byte Solana pubkey."""
    try:
        return len(b58decode(text)) == 32
    except ValueError:
        return False


def format_amount(raw: int, decimals: int) -> str:
    """Format a raw token amount as a human string, no float precision loss.

    Example: format_amount(123456789, 6) == "123.456789".
    Thousands separators are added to the integer part.
    """
    if raw < 0:
        raise ValueError("raw amount must be >= 0")
    digits = str(raw)
    if decimals == 0:
        whole, frac = digits, ""
    else:
        digits = digits.rjust(decimals + 1, "0")
        whole, frac = digits[: -decimals], digits[-decimals:]
    frac = frac.rstrip("0")
    whole_grouped = f"{int(whole):,}"
    return f"{whole_grouped}.{frac}" if frac else whole_grouped


def parse_mint_base64(data_b64: str) -> dict:
    """Parse raw SPL Mint account bytes (82-byte layout) from base64.

    Layout: mint_authority (option<u32=1> + 32-byte pubkey), supply u64 LE,
    decimals u8, is_initialized u8, freeze_authority (option + pubkey).
    Raises ValueError when the layout does not fit.
    """
    raw = base64.b64decode(data_b64, validate=True)
    if len(raw) < 82:
        raise ValueError(f"mint account too short: {len(raw)} bytes (need 82)")

    def _b58_of(b: bytes) -> str:
        num = int.from_bytes(b, "big")
        out = ""
        while num > 0:
            num, rem = divmod(num, 58)
            out = _B58_ALPHABET[rem] + out
        pad = 0
        for byte in b:
            if byte == 0:
                pad += 1
            else:
                break
        return "1" * pad + (out or "")

    def _read_pubkey(buf: bytes, off: int):
        flag = struct.unpack_from("<I", buf, off)[0]
        off += 4
        if flag == 0:
            return None, off
        if flag != 1:
            raise ValueError(f"bad option discriminant: {flag}")
        return _b58_of(buf[off : off + 32]), off + 32

    off = 0
    mint_authority, off = _read_pubkey(raw, off)
    supply = struct.unpack_from("<Q", raw, off)[0]
    off += 8
    decimals = raw[off]
    off += 1
    is_initialized = raw[off] != 0
    off += 1
    freeze_authority, off = _read_pubkey(raw, off)

    return {
        "mint_authority": mint_authority,
        "freeze_authority": freeze_authority,
        "supply_raw": supply,
        "decimals": decimals,
        "is_initialized": is_initialized,
    }


def build_flags(facts: dict) -> list:
    """Deterministic risk flags from mint facts. No model, no guessing."""
    flags = []
    if facts.get("mint_authority"):
        flags.append(
            {
                "id": "mint_authority_active",
                "severity": "high",
                "title": "Mint authority still active",
                "detail": (
                    "The mint authority (" + facts["mint_authority"] + ") can "
                    "create new tokens at any time, increasing supply and "
                    "diluting holders. A revoked (null) mint authority is "
                    "the safer state."
                ),
            }
        )
    else:
        flags.append(
            {
                "id": "mint_authority_revoked",
                "severity": "good",
                "title": "Mint authority revoked",
                "detail": "No one can mint new tokens; total supply is fixed.",
            }
        )
    if facts.get("freeze_authority"):
        flags.append(
            {
                "id": "freeze_authority_active",
                "severity": "high",
                "title": "Freeze authority still active",
                "detail": (
                    "The freeze authority (" + facts["freeze_authority"] + ") "
                    "can freeze any holder's token account, blocking transfers. "
                    "A revoked (null) freeze authority is the safer state."
                ),
            }
        )
    else:
        flags.append(
            {
                "id": "freeze_authority_revoked",
                "severity": "good",
                "title": "Freeze authority revoked",
                "detail": "No one can freeze holder accounts.",
            }
        )
    if facts.get("program") == "spl-token-2022":
        flags.append(
            {
                "id": "token_2022_program",
                "severity": "info",
                "title": "Uses Token-2022 program",
                "detail": (
                    "This mint lives on the newer Token-2022 program, which "
                    "supports extensions (e.g. transfer fees, confidential "
                    "transfers). Check the mint's extensions before judging it."
                ),
            }
        )
    if not facts.get("is_initialized", True):
        flags.append(
            {
                "id": "mint_not_initialized",
                "severity": "high",
                "title": "Mint account not initialized",
                "detail": "The mint account exists but is not initialized; it is not a usable token.",
            }
        )
    return flags


# ---------------------------------------------------------------------------
# Solana RPC (public endpoint, no key)
# ---------------------------------------------------------------------------

def _rpc_call(method: str, params: list) -> tuple:
    """One JSON-RPC call to a public Solana endpoint. Returns (result, url).

    Tries each endpoint in RPC_URLS in order, up to 2 attempts per endpoint
    (backoff 1s). The official endpoint rate-limits bursts and occasionally
    drops connections; the fallback keeps the app working. Every failure
    surfaces as RuntimeError so the tool envelope stays clean
    ({"success": false}) instead of leaking a top-level JSON-RPC error.
    """
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode()
    last_exc: Exception | None = None
    for url in RPC_URLS:
        for attempt in range(2):
            if attempt:
                time.sleep(1)
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": f"solana-token-inspector/{VERSION} (Anna App)",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=RPC_TIMEOUT_S) as resp:
                    payload = json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code in (429, 500, 502, 503, 504):
                    continue
                raise RuntimeError(f"Solana RPC HTTP {exc.code}: {exc.reason}") from exc
            except Exception as exc:  # noqa: BLE001 - URLError/timeout/reset/JSON
                last_exc = exc
                continue
            if payload.get("error"):
                err = payload["error"]
                raise RuntimeError(f"Solana RPC error: {err.get('message', err)}")
            return payload.get("result"), url
    raise RuntimeError(f"Solana RPC failed on all endpoints: {last_exc}")


def fetch_mint(mint: str) -> dict:
    """Fetch + validate a mint account. Returns the facts dict.

    Raises ValueError (bad input / not a mint) or RuntimeError (RPC failure).
    """
    if not is_valid_pubkey(mint):
        raise ValueError(
            "invalid mint address: expected a base58 Solana address "
            "(32-byte public key)"
        )

    result, rpc_url = _rpc_call(
        "getAccountInfo",
        [mint, {"encoding": "jsonParsed", "commitment": "finalized"}],
    )
    value = (result or {}).get("value")
    if value is None:
        raise ValueError(
            "account not found on Solana mainnet — check the address; "
            "it may be a typo or an address that was never created"
        )

    owner = value.get("owner")
    program = None
    if owner == TOKEN_PROGRAM_ID:
        program = "spl-token"
    elif owner == TOKEN_2022_PROGRAM_ID:
        program = "spl-token-2022"
    else:
        raise ValueError(
            "this address is not a token mint: its owner program is "
            f"{owner} (expected the SPL Token or Token-2022 program)"
        )

    data = value.get("data") or {}
    parsed = data.get("parsed") if isinstance(data, dict) else None
    facts = None
    if isinstance(parsed, dict) and parsed.get("type") == "mint":
        info = parsed.get("info") or {}
        try:
            supply_raw = int(info["supply"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("RPC returned a mint without a supply field") from exc
        facts = {
            "mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
            "supply_raw": supply_raw,
            "decimals": int(info["decimals"]),
            "is_initialized": bool(info.get("isInitialized", True)),
        }
    else:
        # Fallback: raw base64 mint layout (covers unparsed / extension mints).
        if isinstance(data, dict) and data.get("encoding") == "base64":
            facts = parse_mint_base64(data["data"][0])
        else:
            raise ValueError(
                "this address is not a token mint: the account data is not "
                "a mint account (parsed type: "
                f"{(parsed or {}).get('type') if isinstance(parsed, dict) else parsed})"
            )

    facts["mint"] = mint
    facts["program"] = program
    facts["program_address"] = owner
    facts["supply"] = format_amount(facts["supply_raw"], facts["decimals"])
    facts["flags"] = build_flags(facts)
    facts["explorer_url"] = f"https://solscan.io/token/{mint}"
    facts["rpc_endpoint"] = rpc_url
    facts["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return facts


# ---------------------------------------------------------------------------
# Tool dispatch + JSON-RPC loop
# ---------------------------------------------------------------------------

def invoke(tool: str, args: dict) -> dict:
    """Dispatcher contract envelope: {"success": bool, "data"|"error"}."""
    if tool == "ping":
        return {"success": True, "data": {"pong": True}}
    if tool == "inspect_token":
        mint = (args or {}).get("mint")
        if not isinstance(mint, str) or not mint.strip():
            return {"success": False, "error": "missing required argument: mint"}
        try:
            facts = fetch_mint(mint.strip())
        except (ValueError, RuntimeError) as exc:
            return {"success": False, "error": str(exc)}
        return {"success": True, "data": facts}
    return {"success": False, "error": f"unknown tool: {tool}"}


def handle(req: dict) -> dict:
    """One JSON-RPC request -> response dict (without jsonrpc/id envelope)."""
    method = req.get("method")
    if method == "describe":
        return {"result": MANIFEST}
    if method == "health":
        return {"result": {"status": "ready", "version": VERSION}}
    if method == "initialize":
        offered = (req.get("params") or {}).get("protocolVersion") or "1.1"
        version = offered if offered in ("1.1", "2.0") else "2.0"
        # No sampling capability: this plugin never calls the host LLM.
        return {
            "result": {
                "protocolVersion": version,
                "serverInfo": {"name": "Solana Token Inspector", "version": VERSION},
                "capabilities": {},
                "client_capabilities": {},
            }
        }
    if method == "shutdown":
        return {"result": {"status": "ok"}}
    if method == "invoke":
        params = req.get("params") or {}
        try:
            return {"result": invoke(params.get("tool", ""), params.get("arguments") or {})}
        except Exception as exc:  # noqa: BLE001 - never crash the stdio loop
            print(f"invoke error: {exc}", file=sys.stderr)
            return {"error": {"code": -32603, "message": str(exc)}}
    return {"error": {"code": -32601, "message": f"unknown method: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            payload = {"error": {"code": -32700, "message": str(exc)}}
            req_id = None
        else:
            payload = handle(req)
            req_id = req.get("id")
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, **payload}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
