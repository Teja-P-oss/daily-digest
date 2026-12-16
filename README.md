# Teja's daily digest

A static, searchable daily research and general-news briefing deployed through Vercel. It supports
two independent generation paths: Codex through a ChatGPT subscription on the Mac, or the OpenAI API
through an on-demand GitHub Action.

Every edition includes one hardware-optimized ML image/video-processing research paper in the first
inside-domain slot. Its notes cover the target hardware, optimization, measured efficiency and image
quality, and deployment limits. The second inside-domain paper rotates through a different engineering
track. Both generation paths use `DIGEST_BRIEF.md` for this daily learning mix.

## Option 1: Generate from the Mac with ChatGPT/Codex

The one-command path is:

```bash
bash run.sh
```

`run.sh` launches Codex CLI with live web search and reuses the Mac's saved ChatGPT login. It pins
generation to `gpt-6-luna` with xhigh reasoning, then asks Codex to research the edition, prepare
valid JSON, run the safe publisher, commit the result, and push it to GitHub. This path uses the
ChatGPT subscription rather than `OPENAI_API_KEY` billing.

Research now uses three parallel Codex workers: inside-domain papers, outside learning, and
markets/earnings. The main agent researches India/world news at the same time, then reviews the
results, writes takeaways, and uses `assemble_digest.py` to merge the section files directly.
Only the main agent validates and publishes. The same workflow applies when generating from a
desktop chat through `AGENTS.md`; see `RESEARCH_WORKFLOW.md` for section ownership and checks.
Parallel work can reduce elapsed time but can use more tokens. No fixed speedup is guaranteed.

The launcher and trusted-project `.codex/config.toml` disable the unused Canva connector by its
app ID and bundled MCP server. A local plugin activation flag alone does not disable the remote
account connection. The project settings apply to new Codex sessions opened in this checkout.
An `AuthRequired` / `invalid_token` error mentioning `openai.canva.com` is a Canva authentication
failure, not digest validation or Git publishing. Reconnect Canva in your plugin settings to restore
design tasks. Existing desktop chats may retain already-started connector transports; reopen the
project in a fresh chat after changing these settings.

Useful commands:

```bash
# Confirm that Codex is installed and signed in with ChatGPT
bash run.sh --check

# Troubleshoot with direct research and no subagents
bash run.sh --serial

# Generate a historical edition
bash run.sh --date 2026-08-15

# Deliberately refresh an existing edition
bash run.sh --date 2026-08-15 --force

# Vacation mode: prepare tomorrow and the following six days
bash run.sh 7
```

If Codex is not signed in, run `codex login` and choose ChatGPT. The script also recognizes the Codex
binary bundled with the ChatGPT desktop app when a separate command-line installation is unavailable.
The Mac must remain awake while this option runs.

Vacation mode accepts 1–7 days and generates each future calendar date separately. Advance editions
never pretend to know future headlines or prices: they contain sourced evergreen India/world learning,
a company-study watchlist with unavailable price fields, the four learning picks, and only US earnings
dates that were already confirmed when the edition was prepared. The
website labels these issues **Prepared ahead** and keeps the homepage on the current issue rather than
jumping to the furthest future date.

Each day is a full, separately researched generation, so a long vacation batch can take substantial
time and consume corresponding Codex or API usage. The script publishes days one at a time; if a later
day fails, earlier successfully pushed days remain available and rerunning the same command skips them.
For the API path, current and historical issues keep the full-quality profile, while advance issues
also keep the full-quality model and medium reasoning by default. Token savings come from prompt
caching, compact archive context, low-redundancy search limits, and compact output instructions.
The cheaper `gpt-5.4-mini` lane is opt-in with `--cheap-advance`; use it only for bounded advance
runs where a small quality tradeoff is acceptable.

When an advance date actually arrives, replace it with live news and market data using:

```bash
bash run.sh --force
```

Or name that date explicitly with `bash run.sh --date YYYY-MM-DD --force`.

You can also open this repository in the Codex desktop app and ask:

```text
Generate and publish Teja's Daily Digest for today. Follow DIGEST_BRIEF.md.
```

## Option 2: Generate through GitHub Actions and the API

This option runs in the cloud while the Mac is off and can be started from GitHub on an iPhone. It
uses separately billed OpenAI API credit.

1. In GitHub, open **Settings → Secrets and variables → Actions**.
2. Create a repository secret named `OPENAI_API_KEY`.
3. Open **Actions → Generate Daily Digest (API) → Run workflow**.
4. Leave the date blank for today's India-time edition, or enter a historical date.
5. For vacation mode, leave the date blank and enter the number of future days in **number_of_days**.
6. Enable **Replace the edition** only when intentionally refreshing existing dates.

The Action is intentionally on-demand and is not scheduled, preventing unexpected API spending. It
uses `gpt-5.6-terra` with medium reasoning for current and historical issues. Advance issues use
the same full-quality model with medium reasoning by default. The cheaper `gpt-5.4-mini` profile is
available only when explicitly requested with `--cheap-advance`. Search context and output limits are
intentionally compact, and can be overridden with `--max-tool-calls` or `--max-output-tokens`.
Concurrent runs are serialized. A repeated run for an existing date exits before calling the API
unless replacement is explicitly enabled.

## Publish a prepared JSON file directly

Codex and the API generator both use the same validated publisher. It can also be called manually:

```bash
bash publish.sh --date 2026-09-06 --input /absolute/path/to/prepared-digest.json
```

Replacing an existing date requires `--force`. The publisher validates the content before touching
the archive. If validation or search-index generation fails, existing files are restored. A successful
push triggers the Vercel deployment.
