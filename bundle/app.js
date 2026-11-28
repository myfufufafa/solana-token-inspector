// Solana Token Inspector — Anna App bundle.
//
// Flow: user pastes a mint address
//   -> anna.tools.invoke (bundled Executa `inspect_token`, public Solana RPC)
//   -> anna.llm.complete (host LLM explains the facts in plain language)
// If the LLM is unavailable (local dev without a bridge, quota, ...), the
// deterministic on-chain facts + risk flags are still shown with a
// locally-built summary — the app never depends on the LLM to be useful.
//
// No API key anywhere. Nothing is stored server-side; only the last mint
// the user typed is kept in the app's own runtime_state for convenience.

import { AnnaAppRuntime } from "/static/anna-apps/_sdk/latest/index.js";

const EXECUTA_HANDLE = "solana-token-inspector";
const EXECUTA_TOOL_ID_FALLBACK = "tool-dev-solana-token-inspector";

const B58_RE = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;

const $ = (id) => document.getElementById(id);

function toolId() {
  const sidecar =
    typeof window !== "undefined" ? window.__ANNA_TOOL_IDS__ : null;
  return (sidecar && sidecar[EXECUTA_HANDLE]) || EXECUTA_TOOL_ID_FALLBACK;
}

// The host RPC layer may return the payload bare or wrapped in
// { ok, result } — normalize so both shapes work.
function unwrap(res) {
  if (res && typeof res === "object" && "result" in res && !("role" in res)) {
    return res.result;
  }
  return res;
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function shortAddr(addr) {
  if (!addr) return "—";
  return addr.length > 16 ? `${addr.slice(0, 6)}…${addr.slice(-4)}` : addr;
}

function severityLabel(sev) {
  return { high: "⚠ High", good: "✓ Good", info: "ℹ Info" }[sev] || sev;
}

function renderFacts(facts) {
  const rows = [
    ["Mint", `<code title="${esc(facts.mint)}">${esc(facts.mint)}</code>`],
    ["Total supply", `<strong>${esc(facts.supply)}</strong> <span class="muted">(${esc(String(facts.supply_raw))} base units)</span>`],
    ["Decimals", esc(String(facts.decimals))],
    ["Token program", facts.program === "spl-token-2022" ? "Token-2022" : "SPL Token"],
    [
      "Mint authority",
      facts.mint_authority
        ? `<code title="${esc(facts.mint_authority)}">${esc(shortAddr(facts.mint_authority))}</code> <span class="badge high">active</span>`
        : `<span class="badge good">revoked</span>`,
    ],
    [
      "Freeze authority",
      facts.freeze_authority
        ? `<code title="${esc(facts.freeze_authority)}">${esc(shortAddr(facts.freeze_authority))}</code> <span class="badge high">active</span>`
        : `<span class="badge good">revoked</span>`,
    ],
    ["Fetched at", esc(facts.fetched_at || "")],
  ];
  $("facts").innerHTML = rows
    .map(([k, v]) => `<div class="fact"><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");
  $("flags").innerHTML = (facts.flags || [])
    .map(
      (f) =>
        `<li class="flag ${esc(f.severity)}"><strong>${esc(severityLabel(f.severity))} — ${esc(f.title)}</strong><span>${esc(f.detail)}</span></li>`,
    )
    .join("");
  $("rpc-source").textContent = `public Solana RPC (${facts.rpc_endpoint || "api.mainnet-beta.solana.com"})`;
  const link = $("explorer-link");
  link.href = facts.explorer_url || `https://solscan.io/token/${encodeURIComponent(facts.mint)}`;
  $("results").classList.remove("hidden");
}

function fallbackSummary(facts) {
  const lines = [
    `Total supply is ${facts.supply} tokens (${facts.decimals} decimals).`,
  ];
  lines.push(
    facts.mint_authority
      ? "The mint authority is still active, so new tokens can be created by its holder."
      : "The mint authority is revoked, so no new tokens can ever be created.",
  );
  lines.push(
    facts.freeze_authority
      ? "The freeze authority is still active, so holder accounts can be frozen by its holder."
      : "The freeze authority is revoked, so holder accounts cannot be frozen.",
  );
  if (facts.program === "spl-token-2022") {
    lines.push("This mint uses the newer Token-2022 program (extensions possible).");
  }
  return lines.join(" ");
}

function explainLanguage(locale) {
  if (!locale) return "English";
  if (locale.toLowerCase().startsWith("id")) return "Indonesian (Bahasa Indonesia)";
  if (locale.toLowerCase().startsWith("zh")) return "Chinese";
  return "English";
}

async function explainWithLlm(anna, facts) {
  const lang = explainLanguage(anna.locale);
  const factsText = JSON.stringify(
    {
      mint: facts.mint,
      program: facts.program,
      supply: facts.supply,
      decimals: facts.decimals,
      mint_authority: facts.mint_authority,
      freeze_authority: facts.freeze_authority,
      flags: (facts.flags || []).map((f) => `${f.severity}: ${f.title}`),
    },
    null,
    2,
  );
  const reply = await anna.llm.complete({
    messages: [
      {
        role: "user",
        content: {
          type: "text",
          text:
            `Explain this Solana token mint to a non-technical user in ${lang}. ` +
            `Use 3-6 short sentences, plain words, no jargon. Say what the token is (from the facts only — do not invent a name), ` +
            `what the supply means, and what the active/revoked mint and freeze authorities mean for someone thinking of holding it. ` +
            `End with one line: "Verdict: LOW / MEDIUM / HIGH caution" based only on the authorities. Do not give financial advice.\n\n` +
            `Facts (JSON):\n${factsText}`,
        },
      },
    ],
    maxTokens: 400,
  });
  const data = unwrap(reply);
  const text = data && data.content ? data.content.text : "";
  if (!text) throw new Error("empty LLM reply");
  return { text, model: data.model || "host LLM" };
}

async function main() {
  const status = $("status");
  const form = $("inspect-form");
  const input = $("mint-input");

  let anna = null;
  try {
    anna = await AnnaAppRuntime.connect();
    window.anna = anna;
  } catch (e) {
    $("standalone-note").classList.remove("hidden");
    status.textContent = "Standalone preview — live inspection needs the Anna host.";
    return;
  }

  // Theme: follow the host theme when the SDK reports it.
  const applyTheme = (theme) => {
    if (theme) document.documentElement.dataset.theme = theme;
  };
  if (anna.theme) applyTheme(anna.theme);
  if (typeof anna.onThemeChange === "function") {
    anna.onThemeChange(({ theme }) => applyTheme(theme));
  }

  try {
    await anna.window.set_title({ title: "Solana Token Inspector" });
  } catch (e) {
    /* title is cosmetic; ignore */
  }

  // Restore the last mint the user inspected (own runtime_state only).
  try {
    const last = await anna.storage.get({ key: "solana-token-inspector:last-mint" });
    const value = last && (last.value ?? last.result?.value);
    if (typeof value === "string" && value) input.value = value;
  } catch (e) {
    /* first run — nothing stored yet */
  }

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.mint;
      form.requestSubmit();
    });
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const mint = input.value.trim();
    $("results").classList.add("hidden");
    if (!B58_RE.test(mint)) {
      status.textContent =
        "That doesn't look like a Solana address — it should be 32–44 base58 characters (no 0, O, I or l).";
      return;
    }
    status.textContent = "Reading the mint account from Solana…";
    $("inspect-btn").disabled = true;
    try {
      const raw = unwrap(
        await anna.tools.invoke({
          tool_id: toolId(),
          method: "inspect_token",
          args: { mint },
        }),
      );
      // The dispatcher unwraps the Executa envelope: on success the call
      // resolves with the tool's `data` payload directly (the facts dict).
      // On failure it rejects with code `tool_failed` and the plugin's
      // error message. The envelope shape is handled defensively too.
      let facts;
      if (raw && raw.success === true && raw.data) {
        facts = raw.data; // envelope shape (defensive; not what the dispatcher returns)
      } else if (raw && raw.success === false) {
        throw new Error(raw.error || "tool call failed");
      } else if (raw && typeof raw.mint === "string" && typeof raw.supply === "string") {
        facts = raw; // dispatcher-unwrapped shape (normal path)
      } else {
        throw new Error("unexpected tool result");
      }
      renderFacts(facts);
      status.textContent = `Done — ${facts.supply} total supply. Asking the LLM to explain…`;

      try {
        const { text, model } = await explainWithLlm(anna, facts);
        $("explanation").textContent = text;
        $("explanation-note").textContent = `Explained by the host LLM (${model}) — uses your Anna quota.`;
        status.textContent = "Done.";
      } catch (llmErr) {
        $("explanation").textContent = fallbackSummary(facts);
        $("explanation-note").textContent =
          `LLM explanation unavailable (${llmErr.message || llmErr.code || "llm_disabled"}) — showing the deterministic summary instead. Facts and risk flags above are unaffected.`;
        status.textContent = "Done — facts shown; LLM explanation unavailable.";
      }

      try {
        await anna.storage.set({ key: "solana-token-inspector:last-mint", value: mint });
      } catch (e) {
        /* storage is a convenience, not a requirement */
      }
    } catch (e) {
      status.textContent = "Error: " + (e.message || String(e));
    } finally {
      $("inspect-btn").disabled = false;
    }
  });
}

main();
