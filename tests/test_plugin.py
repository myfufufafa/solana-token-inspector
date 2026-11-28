#!/usr/bin/env python3
"""Tests for the solana-token-inspector Executa plugin.

Run:  python3 tests/test_plugin.py
Live RPC tests hit the public Solana endpoint (no key) and need network.
Pure-function tests run offline. Exit code 0 = all pass.
"""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "executas", "solana-token-inspector"))

PLUGIN = os.path.join(os.path.dirname(__file__), "..", "executas",
                      "solana-token-inspector", "solana_token_inspector_plugin.py")

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL = "So11111111111111111111111111111111111111112"
PYUSD = "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo"  # Token-2022

passed = failed = 0


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS {name}")
    else:
        failed += 1
        print(f"  FAIL {name} {extra}")


def run_plugin(requests):
    """Send JSON-RPC requests over stdio, return list of response dicts."""
    inp = "\n".join(json.dumps(r) for r in requests)
    out = subprocess.run([sys.executable, PLUGIN], input=inp,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, f"plugin exited {out.returncode}: {out.stderr}"
    return [json.loads(line) for line in out.stdout.strip().split("\n") if line]


def invoke(tool, args, req_id=1):
    resp = run_plugin([{"jsonrpc": "2.0", "method": "invoke", "id": req_id,
                        "params": {"tool": tool, "arguments": args}}])[0]
    assert "result" in resp, f"top-level RPC error: {resp}"
    return resp["result"]


def main():
    import solana_token_inspector_plugin as p

    print("== pure functions (offline) ==")
    check("b58decode USDC == 32 bytes", len(p.b58decode(USDC)) == 32)
    check("is_valid_pubkey(USDC)", p.is_valid_pubkey(USDC))
    check("is_valid_pubkey rejects '0OIl' chars",
          not p.is_valid_pubkey("0OIl1111111111111111111111111111"))
    check("is_valid_pubkey rejects short", not p.is_valid_pubkey("abc"))
    check("is_valid_pubkey rejects empty", not p.is_valid_pubkey(""))
    check("format_amount 123456789/6", p.format_amount(123456789, 6) == "123.456789")
    check("format_amount grouping", p.format_amount(8841793266705508, 6) == "8,841,793,266.705508")
    check("format_amount 0 decimals", p.format_amount(42, 0) == "42")
    check("format_amount trailing zeros trimmed", p.format_amount(1000000, 6) == "1")
    check("format_amount zero", p.format_amount(0, 9) == "0")

    # Manual base64 mint-layout parse: build a fake 82-byte mint and check.
    import base64, struct
    mint_auth = bytes(range(1, 33))
    freeze_auth = bytes(range(33, 65))
    raw = struct.pack("<I", 1) + mint_auth + struct.pack("<Q", 123456789) \
        + bytes([6, 1]) + struct.pack("<I", 1) + freeze_auth
    parsed = p.parse_mint_base64(base64.b64encode(raw).decode())
    check("base64 parse supply", parsed["supply_raw"] == 123456789)
    check("base64 parse decimals", parsed["decimals"] == 6)
    check("base64 parse initialized", parsed["is_initialized"] is True)
    check("base64 parse mint auth round-trips",
          p.b58decode(parsed["mint_authority"]) == mint_auth)
    check("base64 parse freeze auth round-trips",
          p.b58decode(parsed["freeze_authority"]) == freeze_auth)
    raw_revoked = struct.pack("<I", 0) + struct.pack("<Q", 5) + bytes([0, 1]) \
        + struct.pack("<I", 0)
    raw_revoked = raw_revoked + b"\x00" * (82 - len(raw_revoked))
    parsed2 = p.parse_mint_base64(base64.b64encode(raw_revoked).decode())
    check("base64 parse revoked authorities",
          parsed2["mint_authority"] is None and parsed2["freeze_authority"] is None)

    flags = p.build_flags({"mint_authority": "X", "freeze_authority": None,
                           "program": "spl-token", "is_initialized": True})
    check("flags: active mint + revoked freeze",
          [f["id"] for f in flags] == ["mint_authority_active", "freeze_authority_revoked"])

    print("== protocol (offline) ==")
    resp = run_plugin([
        {"jsonrpc": "2.0", "method": "describe", "id": 1},
        {"jsonrpc": "2.0", "method": "health", "id": 2},
        {"jsonrpc": "2.0", "method": "initialize", "id": 3,
         "params": {"protocolVersion": "2.0"}},
        {"jsonrpc": "2.0", "method": "invoke", "id": 4,
         "params": {"tool": "ping", "arguments": {}}},
        {"jsonrpc": "2.0", "method": "bogus", "id": 5},
    ])
    check("describe lists inspect_token",
          any(t["name"] == "inspect_token" for t in resp[0]["result"]["tools"]))
    check("health ready", resp[1]["result"]["status"] == "ready")
    check("initialize echoes 2.0, no sampling declared",
          resp[2]["result"]["protocolVersion"] == "2.0"
          and "sampling" not in resp[2]["result"].get("client_capabilities", {}))
    check("ping pong", resp[3]["result"] == {"success": True, "data": {"pong": True}})
    check("unknown method -> JSON-RPC error", "error" in resp[4])

    print("== live RPC (public endpoint, no key) ==")
    r = invoke("inspect_token", {"mint": USDC})
    check("USDC success", r.get("success") is True, str(r)[:200])
    d = r.get("data", {})
    check("USDC decimals == 6", d.get("decimals") == 6)
    check("USDC program spl-token", d.get("program") == "spl-token")
    check("USDC supply > 1e9", d.get("supply_raw", 0) > 1_000_000_000)
    check("USDC mint authority set", bool(d.get("mint_authority")))
    check("USDC freeze authority set", bool(d.get("freeze_authority")))
    check("USDC flags both high",
          [f["id"] for f in d.get("flags", [])] ==
          ["mint_authority_active", "freeze_authority_active"])

    r = invoke("inspect_token", {"mint": WSOL})
    d = r.get("data", {})
    check("wSOL success + revoked authorities",
          r.get("success") is True and d.get("mint_authority") is None
          and d.get("freeze_authority") is None, str(r)[:200])
    check("wSOL decimals == 9", d.get("decimals") == 9)

    r = invoke("inspect_token", {"mint": PYUSD})
    d = r.get("data", {})
    check("PYUSD Token-2022 detected",
          r.get("success") is True and d.get("program") == "spl-token-2022",
          str(r)[:200])
    check("PYUSD has token_2022 info flag",
          "token_2022_program" in [f["id"] for f in d.get("flags", [])])

    r = invoke("inspect_token", {"mint": "not-an-address!!!"})
    check("invalid address -> clean error",
          r.get("success") is False and "invalid mint address" in r.get("error", ""))
    r = invoke("inspect_token", {"mint": "11111111111111111111111111111111"})
    check("system program -> not a mint error",
          r.get("success") is False and "not a token mint" in r.get("error", ""))
    r = invoke("inspect_token", {"mint": ""})
    check("empty mint -> clean error", r.get("success") is False)

    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
