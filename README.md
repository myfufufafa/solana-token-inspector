# Solana Token Inspector — Anna App

**Status: READY TO SUBMIT (except publish — see below).** Built for the
[Anna AI OS Founding Builder Challenge 2026](https://dorahacks.io/hackathon/2349/detail)
(DoraHacks). Monthly grants per app: $50 (200+ MAU) up to $5,000 (20,000+
MAU), from an $80,000/month pool. Qualification deadline: **30 Nov 2026**;
grants continue monthly until **31 Mar 2027**. Requirement: app approved +
published on the Anna Marketplace + 200+ Qualified MAU in a month.

## What it does

Paste any Solana token mint address. The app reads the mint account straight
from the public Solana RPC and shows what actually matters before you touch
a token:

- **Total supply** (raw + human-readable) and **decimals**
- **Mint authority** — can someone still print new tokens? (active / revoked)
- **Freeze authority** — can someone still freeze holder accounts? (active / revoked)
- **Token program** — SPL Token vs Token-2022
- **Deterministic risk flags** (no model, no guessing) + a **plain-language
  explanation from Anna's built-in LLM** with a LOW / MEDIUM / HIGH caution
  verdict based only on the on-chain authorities

One-click examples: USDC, USDT, wSOL, PYUSD. Nothing you paste is stored.
No API key anywhere. Not financial advice — a live mint authority is normal
for a stablecoin (USDC, USDT) and a red flag for a memecoin.

## Architecture

```
bundle/                 Static SPA (iframe) — no build step, no external assets
  index.html            Input + results UI
  app.js                AnnaAppRuntime.connect()
                          -> anna.tools.invoke  (bundled Executa)
                          -> anna.llm.complete (host LLM explains the facts)
                          -> anna.storage       (remembers only the last mint typed)
  style.css             Theme-aware (follows anna.theme / prefers-color-scheme)

executas/solana-token-inspector/
  solana_token_inspector_plugin.py   Python stdlib only, JSON-RPC 2.0 over stdio
    tools: inspect_token(mint), ping
    RPC: getAccountInfo (jsonParsed, finalized) against public endpoints
         https://api.mainnet-beta.solana.com (primary)
         https://solana-rpc.publicnode.com  (fallback, no key)
    Fallback parser: raw 82-byte mint layout from base64, for unparsed mints
    Risk flags computed deterministically from authorities (see plugin docstring)

manifest.json           Schema 4, required_executas: tool-dev-solana-token-inspector
app.json                Store listing metadata (category: data)
fixtures/mock-llm.jsonl Canned llm.complete response for offline dev
tests/test_plugin.py    36 checks (offline unit + protocol + live RPC)
tests/e2e-headless.mjs  Headless-Chrome CDP drive of the mock dashboard
```

Key design decision: the Executa returns **facts + deterministic flags only**;
the plain-language explanation is produced by `anna.llm.complete` in the
bundle. That keeps the plugin fully testable offline (no model needed) and
means the app stays useful even when the LLM is unavailable — it falls back
to a locally-built summary. The plugin deliberately declares **no sampling
capability** (it never calls the host LLM itself).

## Install / dev / validate (no login needed)

Prerequisites: Node.js 22+, `uv`, `@anna-ai/cli` (all verified working).

```bash
npm i -g @anna-ai/cli
curl -LsSf https://astral.sh/uv/install.sh | sh   # adds ~/.local/bin/uv

cd anna-app
anna-app validate            # schema + UI static + tool_id linter
anna-app validate --strict   # also greps the bundle for unimplemented Host API calls

# Local harness (no login, no Nexus checkout):
anna-app dev --mock-llm fixtures/mock-llm.jsonl
# -> dashboard http://localhost:5180/  (mock LLM serves the canned explanation)
# Real LLM instead (needs `anna-app login` — NOT done here):
anna-app dev

# Tests
python3 tests/test_plugin.py
# Headless browser E2E (needs a working headless Chrome; see Limitations):
node tests/e2e-headless.mjs
```

## Verification results (15 Nov 2026, WIB)

Environment: CLI `@anna-ai/cli` 0.1.64, runtime-local 0.2.0a33,
dispatcher schema 0.33.0, Node v24.22.1, uv 0.13.8, Python 3.12.3.

- `anna-app validate` — **PASS**; `anna-app validate --strict` — **PASS**
- `node --check bundle/app.js` — OK
- `python3 tests/test_plugin.py` — **36 passed, 0 failed**, including live RPC:
  - **USDC** `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`:
    supply **8,841,793,266.705508**, decimals 6, mint authority
    `BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG` (active), freeze authority
    `7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar` (active) — both flags HIGH.
    (A later run showed supply 9,111,658,506.686609 — live chain data moves
    as Circle mints/burns.)
  - **wSOL** `So11111111111111111111111111111111111111112`: supply 0,
    decimals 9, both authorities **revoked**.
  - **PYUSD** `2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo`: detected as
    **Token-2022**, supply 784,697,136.029054, decimals 6, both authorities
    active + `token_2022_program` info flag.
  - **USDT** `Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB`: supply
    3,839,903,039.919621, decimals 6, both authorities active.
  - Error paths (all clean `{"success": false, "error": ...}` envelopes):
    invalid address, too-short address, System Program address ("not a token
    mint"), random nonexistent address ("account not found"), empty input.
- `anna-app dev` harness (no login) — **boots**: bridge ready, executa
  `tool-dev-solana-token-inspector` discovered, mock LLM active, dashboard
  HTTP 200, bundle + SDK HTTP 200.
- Full dispatcher round-trip over HTTP (`POST /api/session/call`, the same
  path the iframe SDK uses):
  - `tools.invoke inspect_token` (USDC) → **real live on-chain facts**
    through the production dispatcher + stdio plugin.
  - `llm.complete` → **mock fixture text** returned correctly.
  - `storage.set/get` → round-trips the last mint.
  - Error path → `{"ok": false, "error": {"code": "tool_failed",
    "message": "invalid mint address: ..."}}` — the plugin's clean message
    surfaces to the UI.
  - **Bug found & fixed by this test:** the dispatcher unwraps the Executa
    envelope, so `tools.invoke` resolves with the `data` payload directly
    (not `{"success": true, "data": ...}`). `bundle/app.js` now handles
    both shapes (see comment in code).

## Submit sprint (28 Nov 2026, WIB)

- Re-verified with CLI 0.1.69 (was 0.1.64): `anna-app validate` PASS,
  `validate --strict` PASS, `python3 tests/test_plugin.py` **36 passed,
  0 failed** (live RPC: USDC supply 8,891,213,569.268522 at capture time).
- Public repo: https://github.com/myfufufafa/solana-token-inspector
  (commits `0ec52b3`, `b3e1a5f`).
- Assets in `assets/`: `logo.png` / `logo-512.png`, `shot-1-empty.png`,
  `shot-2-usdc.png`, `shot-3-usdc-explanation.png`, `shot-4-wsol.png`
  (captured from the live dev harness via Playwright Chromium CDP —
  `/opt/meta-chromium/chrome` refuses headless startup in this sandbox,
  the Playwright `chromium-1255` binary works), `demo-video.mp4`
  (72.8 s: screenshots + TTS narration per `DEMO_SCRIPT.md`, assembled
  with ffmpeg — a screenshot slideshow, NOT a live screen recording).
- **BLOCKED — login:** `anna-app login --host https://anna.partners`
  issues a device code; approval must happen in a browser at
  `https://anna.partners/anna-apps/dev/confirm?user_code=<CODE>`.
  No Anna account exists yet. Until login + Verified Developer + review
  are done, `anna-app publish` and the DoraHacks submission cannot proceed
  (DoraHacks rules: only a published Marketplace app is eligible).
- **Deadline note (found 28 Nov on the DoraHacks page):** the Founding
  Builder qualification window was EXTENDED from 30 Nov 2026 to
  **31 Mar 2027** — so 30 Nov is no longer a hard cliff for qualifying
  (the DoraHacks listing itself closes 30 Nov 15:59 UTC).

## Limitations (honest)

1. **Publish NOT done** — deliberately. Publishing needs `anna-app login`
   (a real Anna account) + a Verified Developer flag + review. Steps for the
   parent/Mas: `anna-app login` → activate Verified Developer in the
   Developer Console → `anna-app publish` → fill the Listing tab (name,
   tagline, description, logo, screenshots — copy from `app.json` /
   `SUBMISSION.md`) → submit for review → publish on the Marketplace.
   No account was created and no login was performed while building this.
2. **Real LLM not tested end-to-end** — `llm.complete` was verified only
   against the mock fixture (no login → no real Nexus bridge). The call
   shape follows the official `anna-app-llm-demo` example and the
   `llm-and-agent` docs; the fallback summary covers the failure case.
3. **Headless-browser E2E not runnable in this sandbox** — the bundled Muse
   Browser refuses headless startup here (`Hatch WebGL domain policy is
   required for browser startup`). `tests/e2e-headless.mjs` is kept for
   running on a normal dev machine; the dispatcher-level HTTP round-trip
   above is the equivalent verification done here.
4. **Public RPC rate limits** — `api.mainnet-beta.solana.com` throttles
   bursts (observed: dropped connections under rapid sequential calls). The
   plugin retries (2 attempts per endpoint) and falls back to
   `solana-rpc.publicnode.com`. Under heavy load a lookup can still fail
   with a clear error; the user just retries.
5. **Dev slug vs marketplace slug** — the local harness derives the dev slug
   from the directory name (`anna-app`); the intended Marketplace slug is
   `solana-token-inspector` (set at app creation in the Developer Console,
   immutable afterwards).
6. **MAU is not guaranteed** — 200+ Qualified MAU/month needs real
   distribution after publish (see the plan in `SUBMISSION.md`). Nothing
   here inflates or fakes usage.

## Publish checklist (for the parent / Mas)

- [ ] `anna-app login` (Anna account)
- [ ] Verified Developer activated (Developer Console)
- [ ] `anna-app publish` (creates the app + first version)
- [ ] Listing tab: copy name/tagline/description from `app.json`; add logo
      + screenshots (take them from the dev dashboard flow in `DEMO_SCRIPT.md`)
- [ ] Submit for review; fix any reviewer notes
- [ ] Record the 1–3 min demo video (script: `DEMO_SCRIPT.md`) for DoraHacks
- [ ] Submit to DoraHacks with `SUBMISSION.md` as the base text
- [ ] Distribute for 200+ MAU (plan in `SUBMISSION.md`)
