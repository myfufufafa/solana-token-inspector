# DEMO SCRIPT — Solana Token Inspector (1–3 min video)

> No video was recorded during the build (per task rules). Record this after
> publish, or against the local harness (`anna-app dev --mock-llm
> fixtures/mock-llm.jsonl`, dashboard http://localhost:5180/).
> Total target: ~2 minutes. One continuous screen recording, no edits
> needed except trimming the ends. Narrate in English (global audience).

## Setup before recording

- `anna-app dev --mock-llm fixtures/mock-llm.jsonl` running, dashboard open
  (or the installed app open in Anna, for the real-LLM version).
- Close unrelated tabs. Window sized ~560×640 (the app's default size).
- Clipboard ready with the USDC mint:
  `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`

## Script

| Time | Say (narration) | Show (on screen) |
|---|---|---|
| 0:00–0:15 | "Before you buy any Solana token, there are two questions that matter: can someone still print more of it, and can someone freeze your tokens? Both answers live in the mint account — and this app reads it for you in one click." | App open, empty state. Cursor over the input + example chips (USDC, USDT, wSOL, PYUSD). |
| 0:15–0:35 | "Paste any mint address — let's take USDC — and hit Inspect." | Paste the USDC mint, click **Inspect**. Status changes to "Reading the mint account from Solana…". |
| 0:35–1:05 | "Straight from the chain: total supply, about 8.8 billion, six decimals, SPL Token program. And here are the two authorities: the mint authority is still active, and so is the freeze authority." | Facts table visible. Point at supply, decimals, mint authority "active", freeze authority "active". |
| 1:05–1:30 | "Those are red flags for a memecoin — but for USDC they're expected. The issuer has to mint and burn as dollars move in and out, and it can freeze accounts when the law requires it. The app explains that in plain language." | Risk flags (both HIGH) visible, then scroll to the plain-language explanation. Read the verdict line aloud: "LOW caution (for a stablecoin with a known issuer)". |
| 1:30–1:50 | "Now the opposite case — wrapped SOL. Both authorities revoked: nobody can ever mint more or freeze your account." | Click the **wSOL** chip. Facts update: supply 0, both authorities "revoked", flags green "Good". |
| 1:50–2:10 | "No API key, nothing you paste is stored, and it works on any SPL or Token-2022 mint. Check before you ape — Solana Token Inspector, on the Anna Marketplace." | Back to the empty state / app title. End card: app name + "Anna AI OS Founding Builder Challenge 2026". |

## If the real LLM is used (installed app, not mock)

- The explanation text will differ from the mock fixture — that is fine,
  even better: it proves the live `llm.complete` path.
- Keep the same beats; read whatever verdict line appears.

## B-roll / screenshots (for the listing + DoraHacks)

1. Empty state with example chips.
2. USDC result: facts + both HIGH flags.
3. wSOL result: both authorities revoked (green flags).
4. Explanation section (USDC).
