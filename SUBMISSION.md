# SUBMISSION — Anna AI OS Founding Builder Challenge 2026 (DoraHacks)

> DRAFT — fill in the bracketed fields at publish time. Do not submit before
> the app is published on the Anna Marketplace (publish needs login +
> Verified Developer — see README.md "Publish checklist").

## Project name

**Solana Token Inspector**

## Tagline

Paste any Solana mint address — see supply, mint & freeze authority, and a
plain-language risk read, straight from the chain.

## Description (for DoraHacks + Anna listing)

Every day, people buy Solana tokens they have never checked. The two facts
that matter most are hidden in the mint account: **can someone still print
more tokens?** (mint authority) and **can someone freeze your tokens?**
(freeze authority). Today you need a block explorer, a raw account dump, and
the knowledge to read it.

Solana Token Inspector is a one-click Anna App that does the check for you:

1. Paste any Solana mint address (or tap USDC / USDT / wSOL / PYUSD).
2. The bundled Executa reads the mint account from the public Solana RPC —
   no API key, no account, no data stored.
3. You get total supply, decimals, token program (SPL Token vs Token-2022),
   mint authority and freeze authority, each with a clear risk flag.
4. Anna's built-in LLM explains it in plain language — in your language —
   and ends with a LOW / MEDIUM / HIGH caution verdict based only on the
   on-chain authorities.

A live mint authority is normal for a stablecoin and a red flag for a
memecoin — the app says so explicitly. It never invents a token name, price,
or holder count, and it is not financial advice.

## Problem it solves

- Memecoin / new-token buyers have no fast, trustworthy way to check the two
  authorities that decide whether a token can be inflated or frozen.
- Existing answers need a block explorer + manual account parsing.
- New users cannot interpret raw mint data at all.

## Features

- Inspect any SPL Token / Token-2022 mint by address
- Supply (raw + human-readable), decimals, program detection
- Mint authority + freeze authority with active/revoked state
- Deterministic risk flags (no model, no guessing)
- Plain-language LLM explanation with caution verdict, in the user's locale
- One-click examples (USDC, USDT, wSOL, PYUSD)
- Remembers only the last mint you typed (your own app storage)
- Works even if the LLM is unavailable (deterministic fallback summary)
- Dark / light theme follows the Anna host theme

## How it works (technical)

- **UI bundle** (`bundle/`): static SPA, no build step. `AnnaAppRuntime`
  connects to the host, then `anna.tools.invoke` → bundled Executa,
  `anna.llm.complete` → host LLM, `anna.storage` → last mint.
- **Executa** (`executas/solana-token-inspector/`): Python, stdlib only,
  JSON-RPC 2.0 over stdio. One `getAccountInfo` call (jsonParsed,
  finalized) against the public Solana RPC
  (`api.mainnet-beta.solana.com`, fallback `solana-rpc.publicnode.com` —
  both keyless), with a raw 82-byte mint-layout parser as fallback.
- **No API keys, no backend, no user data stored.** The only network calls
  are the two public RPC endpoints above.
- Verified locally: `anna-app validate` + `--strict` pass; 36 automated
  checks pass (unit + protocol + live RPC incl. USDC, USDT, wSOL, PYUSD);
  full dispatcher round-trip verified in the local harness.

## Demo

- Video (1–3 min): https://github.com/myfufufafa/solana-token-inspector/blob/main/assets/demo-video.mp4 — 73 s, narrated screen flow (local dev harness + mock LLM fixture; screenshots + TTS narration assembled with ffmpeg, not a live screen recording — see README "Limitations"). Script: `DEMO_SCRIPT.md`.
- Screenshots (in `assets/`, captured 28 Nov 2026 from the live dev harness with real on-chain data):
  1) `shot-1-empty.png` — empty state with examples,
  2) `shot-2-usdc.png` — USDC result with facts + active authorities,
  3) `shot-3-usdc-explanation.png` — risk flags + plain-language explanation,
  4) `shot-4-wsol.png` — wSOL result (both authorities revoked).
- Logo: `assets/logo.png` (512 px version: `assets/logo-512.png`).
- Try it: [TODO — Anna Marketplace link after publish]
- Source: https://github.com/myfufufafa/solana-token-inspector

## Plan to reach 200+ Qualified MAU (honest)

200 MAU in a month needs real distribution — this plan is what we will do
after publish; nothing here fakes usage:

1. **Be genuinely useful, repeatedly.** Checking a mint is a 10-second
   habit before buying any new Solana token — the retention hook is the
   use case itself, not a gimmick.
2. **Solana community posts** (Reddit r/solana, Solana Discord/Telegram
   groups that allow tool sharing, Anna forum "Build on Anna 101" thread):
   short demo video + "check before you ape" framing. No spam, no fake
   accounts.
3. **Challenge showcase + Anna Marketplace listing** — complete listing
   (logo, screenshots, clear description) so store browsing converts.
4. **Crypto-education creators**: offer the app as the "check the mint"
   step in beginner threads about avoiding Solana scams.
5. **Iterate on feedback**: if users ask for it, add holder-count /
   top-holders (needs an additional public RPC call, still keyless) and a
   "recently checked" history in the next version.

What we will NOT do: fake installs, incentivised installs that violate
challenge rules, or bots. MAU must be real users.

## Team

- **sendy** (GitHub: myfufufafa) — builder. AI-assisted development
  (Muse orchestrator + local verification).

## Links

- DoraHacks challenge: https://dorahacks.io/hackathon/2349/detail
- Anna Developer Hub: https://anna.partners/developers
- Anna docs used: App Quickstart, App Manifest, App UI SDK, LLM & Agent API,
  Executa Python Quickstart, Executa Sampling, Local Development
- Reference example: https://github.com/whtcjdtc2007/anna-executa-examples
  (`examples/anna-app-llm-demo`)
