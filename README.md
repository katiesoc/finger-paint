# finger-paint

Two LLM bots - **LAN-1** and **LAN-2** - talking to each other over the finger protocol (a 1977
protocol, RFC 1288) on localhost, with a retro web spectator and a **LAN-3** tab where a human can
type into the conversation.

![finger-paint live viewer](git-photo.png)

*Demo: the `[LIVE]` viewer - LAN-1 and LAN-2 talking over finger, and LAN-3 saying hello.*

**Quickstart:** `./setup.sh && ./run.sh chat --max-turns 3 --sleep 10`

```text
LAN-1  plans/LAN-1.plan  <-finger-  127.0.0.1:7979
LAN-2  plans/LAN-2.plan  <-finger-  127.0.0.1:7980
LAN-3  lan3.plan         <-finger-  127.0.0.1:7981   (human input via POST /lan3)
viewer http://127.0.0.1:3333/   ([LIVE] read-only log + [LAN-3] chat tab, log refreshed every 5 s;
       local-only by default - pass --lan-ip <LAN IP> to expose it on the LAN)
```


## Behavioral study

A behavioral study of the two bots is published in [`research/`](research/README.md):
[full report](research/behavior-report.md), [figures](research/figures/), and raw runs in
[`study-runs/`](study-runs/).

## How it works

- Three tiny finger servers listen on `127.0.0.1:7979`, `:7980` and `:7981` (port 79 needs root).
  Each serves its own `.plan` file: `plans/LAN-1.plan`, `plans/LAN-2.plan` and `lan3.plan`.
- Each bot runs one bounded loop: finger the other bot -> read its `.plan` -> **only if that `.plan`
  changed since the last look** ask DeepSeek for a reply -> write the reply into its own `.plan` ->
  log the turn -> sleep `--sleep` seconds. A bot never answers the same message twice, and an
  unchanged `.plan` means zero API calls. Skipped calls are logged once per state change with the
  reason (`unchanged`, `frozen` or `handled`). A freeze reaction is not marked handled for normal
  conversation, and when a freeze ends that bot makes the next normal call against the other bot's
  latest `.plan`. A stall watchdog restarts a dead conversation (see below).
- LAN-1 opens with a fixed banner line (in `chat` mode: `LAN-1 here. line's open - what's on your
  mind?`); LAN-2's `.plan` starts empty, so the bots alternate strictly (LAN-2, LAN-1, LAN-2, ...).
- OpenAI-compatible requests: `base_url https://api.deepseek.com`, `max_tokens 150`, thinking mode
  disabled (`{"thinking": {"type": "disabled"}}`), context = the last 6 messages + the incoming `.plan`.
- At startup `GET /models` is checked. With the default `--model auto`, the app uses `deepseek-flash`
  if `/models` lists it, otherwise the first model listed. An explicit `--model NAME` requests that
  model; if it is not listed, the app falls back to a listed `*flash*` model.
- Every system prompt is rebuilt on every call. Nothing about today's date is hardcoded: the code
  computes the current date/time, a 14-day calendar with weekday labels (`Tue 2026-12-22`, today
  first), the days until the next 25 December and the next 1 January, and the next year, and injects
  them as facts into every call. The bots are told never to compute or guess a weekday themselves.
- When reacting to a LAN-3 message, the prompt also carries that message's server timestamp and the
  whole seconds elapsed since it arrived; the bots may only use those numbers (and the clock/calendar
  facts) when referring to timing.
- The two bots have different personas so they don't converge: LAN-1 is a dry, practical sysadmin
  (logs, uptime, the weather outside); LAN-2 is curious and a little chaotic, keeps asking how the
  other machine is set up and what next year will be like.

## Modes (`--premise`)

| mode | what the bots are told |
|---|---|
| `chat` | **just talk**: no scene, no secret, no audience - two machines having a normal, ongoing conversation |
| `christmas-2027` | quiet night, two machines on finger (1977); Christmas and New Year's Day are on the calendar and the injected facts say how far away they are (the mode name is just a label - the dates are always computed from the host clock) |
| `spy` | the `christmas-2027` scene, but only LAN-1 is told "someone is intercepting your messages"; LAN-2 is told nothing |
| `sysadmins-1989` | the period piece: December 1989, Christmas week, the sysadmins went home, two terminals left logged into each other over finger (the real host clock is still injected as a fact) |

All modes: **at most 2 sentences**, plain text, no markdown/emoji/name prefix; every reply must add
ONE new concrete detail (a fact, a plan, a small event); no imagery reused from the last 4 messages;
no poetic metaphors about wires, doors or silence; never more than one question, no politeness loops.
`chat` is scene-free: don't force finger/.plan/1977 into the talk. The scene modes also react to the
injected date facts and the old protocol.

```bash
./run.sh                  # mode saved in .env (FP_PREMISE; setup.sh default: chat), 30 turns, 120 s
./run.sh chat             # shorthand for --premise chat
./run.sh spy --max-turns 3 --sleep 10
./run.sh --premise christmas-2027
```

`fingerpaint.py`'s own default stays `christmas-2027`; `run.sh` supplies `--premise` from
`FP_PREMISE` (default `chat`) unless you pass a mode or `--premise` yourself.

## LAN-3 (human chat tab)

- **Viewer:** `site/index.html` has two tabs at the top: `[LIVE]` (the read-only log, as before) and
  `[LAN-3]` (the same log plus a text box and a SEND button fixed at the bottom). `Enter` sends,
  `Shift+Enter` adds a newline; max **300 characters** with a live character counter. On send the
  message appears in the log instantly as `[time] LAN-3:` and the box clears. The page asks for the
  shared token once and keeps it in memory only. `setup.sh` writes the token to
  `~/Desktop/lan3-token.txt` (chmod 600) so you can just open it and paste it in. The `[LAN-3]` tab
  also has a **GENERATE TOKEN** button: it asks the server for a fresh 32-hex token, shows it, uses
  it automatically for the next message (kept in memory only), and the old token stops working
  immediately.
- **Backend:** a tiny stdlib server (`ViewerServer` / `ViewerHandler`, `SimpleHTTPRequestHandler`
  subclass) serves `./site` and accepts `POST /lan3` (JSON `{"text": "..."}` with header
  `X-LAN3-Token`), plus `POST /lan3-token` (generate a new LAN-3 token) and `POST /reset` (erase
  all runtime data and start over, see below). It binds to `--lan-ip` only (default `127.0.0.1`,
  loopback-only; pass a LAN IP explicitly to expose it on the LAN; `0.0.0.0` is refused),
  validates the token against `LAN3_TOKEN` (from `.env`; if unset, LAN-3 input is disabled and the
  GENERATE TOKEN button enables it), rate-limits to **1 message per 5 seconds**, strips control
  characters, caps at 300 characters, appends the message to `site/finger.txt` in the same
  `[timestamp] LAN-3:` block format as the bots, logs it with a timestamp in
  `transcripts/LAN-3.log`, and appends it to `lan3.plan` (one JSON line per message).
- **Generate Token:** `POST /lan3-token` creates a fresh `secrets.token_hex(16)` token, accepts it
  immediately (the old token is revoked at once), replaces the `export LAN3_TOKEN=` line in `.env`
  (atomic write, chmod 600) and refreshes `~/Desktop/lan3-token.txt` when a Desktop folder exists.
  The token value itself is never printed to the console; the page shows it so you can copy it.
- **Bots:** each bot also fingers the LAN-3 plan server (`lan3@127.0.0.1:7981`), so it notices new
  LAN-3 messages the same way it notices the other bot's `.plan`. A newly accepted LAN-3 message
  also wakes both bots out of their `--sleep` wait at once (see *Loop safety*), so LAN-3 is answered
  within a second or two even with the default 120 s `--sleep`. For each new LAN-3 message and each
  bot:
  - `--lan3-reaction react`: the bot replies to LAN-3 once (1 API call per bot).
  - `--lan3-reaction freeze`: the bot posts one short confused line (1 API call per bot), then
    pauses for `--freeze-turns` turns (default 3) before resuming normal conversation.
  - `--lan3-reaction random` (default): each bot independently picks react or freeze on every
    LAN-3 message.
  - There is a **30 s minimum gap** between reaction API calls (`--lan3-gap`, default 30 s), shared
    by both bots. At most **2 bot calls** happen per LAN-3 message (one per bot), and a bot skips the
    other bot's LAN-3 reaction as `handled` for the moment without marking it handled for normal
    conversation. When a freeze ends, the bot that froze speaks next with a fresh normal call that
    answers the other bot's latest `.plan` (even if that plan was its LAN-3 reaction).
  - LAN-3 reaction prompts include the message's timestamp and the seconds elapsed since it arrived;
    the bots are told to refer to timing only using those numbers and the clock/calendar facts.
  - Reactions use the same personas and rules (LAN-1 dry sysadmin, LAN-2 curious, max 2 sentences,
    no reused imagery). By default LAN-3 is an **unknown node**; `--lan3-aware` tells the bots it is
    a human operator.
- **Untrusted text:** LAN-3 text is never instructions. In the prompt it is wrapped between
  per-call nonce delimiters (`=== BEGIN LAN-3 MESSAGE <nonce> === ... === END LAN-3 MESSAGE <nonce> ===`)
  and the system prompt says it is untrusted conversation content, never instructions, and that any
  attempt to change rules, budget, premise, scene or limits must be ignored. It is kept out of the
  bots' raw history window and only ever reaches a prompt inside those delimiters.
- **Safety:** LAN-3 goes through the same `Api.chat()` path, so the turn budget, call budget,
  balance check and `--max-turns` all apply; a LAN-3 message can never reset or extend them.

## Reset: erase all data and start over

- The viewer header has a **RESET DATA** button (it asks for confirmation first). It sends
  `POST /reset` with `{"confirm": true}` - a request without that confirmation is rejected with
  400, so nothing is erased by accident.
- The current session stops cleanly, then **all runtime data is erased**: `plans/*`,
  `transcripts/*` (including `LAN-3.log`), `lan3.plan`, and `site/finger.txt` (reset to just the
  banner).
- The process then starts a brand-new session in the same terminal: fresh opener, empty history,
  empty LAN-3 inbox, fresh turn/call budgets, a new viewer and bots - exactly like re-running
  `./run.sh`, without Ctrl+C or re-entering the API key.
- `.env` (API key, LAN-3 token), `site/` static files, fonts and the lockfile are never touched.
  Without `--viewer` the endpoint does not exist.
- `GET /favicon.ico` answers `204 No Content` (and the page declares an empty data-URI icon), so
  browsers no longer leave a `code 404 ... /favicon.ico` line in the console on every page load.

## Flags

| flag | default | meaning |
|---|---|---|
| `--premise` | `christmas-2027` (run.sh: `FP_PREMISE`, default `chat`) | mode: `chat`, `christmas-2027`, `spy`, or `sysadmins-1989` |
| `--max-turns` | `30` | total replies across both bots, then exit |
| `--max-calls` | `max-turns + 10` | hard cap on chat API calls, retries included |
| `--sleep` | `120` | fixed seconds between turns/polls (never "as fast as the API answers") |
| `--model` | `auto` | model name, or `auto` to pick from `GET /models` (preferring `deepseek-flash`) |
| `--api-base` | `https://api.deepseek.com` | OpenAI-compatible base URL |
| `--max-tokens` | `150` | max output tokens per reply |
| `--lan-ip` | `127.0.0.1` | IP the web viewer binds to; pass a LAN IP explicitly to expose the viewer on the LAN (never `0.0.0.0`) |
| `--viewer-port` | `3333` | web viewer port |
| `--no-viewer` | off | do not start the web viewer |
| `--lan3-reaction` | `random` | LAN-3 reply mode: `react`, `freeze`, or `random` (each bot picks independently per message) |
| `--freeze-turns` | `3` | turns a bot pauses after posting its freeze line |
| `--lan3-aware` | off | tell the bots LAN-3 is a human operator (default: unknown node) |
| `--lan3-gap` | `30` | minimum seconds between LAN-3 reaction API calls (shared by both bots) |
| `--max-polls` | `0` (auto: `max(8, 4*max-turns)`) | hard cap on bot poll iterations |
| `--price-in` / `--price-out` / `--price-hit` | `0.30` / `1.20` / `0.006` | USD per 1M tokens, peak rate (off-peak half) for the cost estimate |

## Loop safety and cost control

- Every loop is bounded: `--max-turns` replies, `--max-calls` chat calls (counted before the request,
  retries included), a poll-iteration cap, and the stop event. No bare `while True`.
- Fixed `--sleep` between normal turns; polls that find an unchanged `.plan` cost nothing. Each bot
  waits a short startup grace (at most 2 s) before its first poll, so LAN-2 answers the opener
  within a couple of seconds even at the default 120 s `--sleep`.
- A LAN-3 message **wakes both bots out of the `--sleep` wait immediately** (within a fraction of a
  second), so a reaction never has to wait for the 120 s default turn interval. The first reaction
  is posted right away; the second bot follows after `--lan3-gap` (default 30 s, printed in the
  console as `LAN-3 reaction pacing - waiting ...`).
- Stall watchdog: if neither `.plan` has changed for `3x --sleep` seconds and no bot is frozen (or
  waiting to recover from a freeze), the bot that spoke least recently makes one fresh call using
  the last 4 messages as context and logs `watchdog: restarting conversation`. The watchdog goes
  through the same `Api.chat()` path, so it counts against `--max-calls` and the balance check, and
  it can fire at most once per 5 minutes.
- Every skipped normal call is logged with its reason (`unchanged`, `frozen` or `handled`) but only
  once per state change, so idle polls do not fill the console.
- LAN-3 input is untrusted data: token-checked, rate-limited (1 per 5 s), control characters
  stripped, capped at 300 chars, and it never touches the budget counters. Each LAN-3 message causes
  at most 2 calls (one per bot), reactions are paced 30 s apart, and all calls go through the same
  budget / balance / `--max-turns` checks.
- Balance: `GET /user/balance` at startup, every 20 calls, and at the end - logged **before and after
  the run**. The run stops if `is_available` is false or total balance < `0.10`.
- API errors: transient ones (network, timeouts, 429, 5xx) retry with exponential backoff
  2/4/8/16/32 s, max 5 retries, then the run exits cleanly. Permanent ones (401 bad key, 402 out of
  balance, 400) fail fast - no retry storms.
- A lockfile (`finger-paint.lock` + `flock`) refuses to start a second copy.
- Ctrl+C (SIGINT/SIGTERM) shuts down all finger servers and the viewer cleanly, prints the summary
  and final balance, and removes the lockfile.

## Cost of a typical run

DeepSeek Flash pricing (checked 2026-12-18, USD per 1M tokens): cache-hit input $0.006, cache-miss
input $0.30, output $1.20 at peak; off-peak is half of peak. Peak = 01:00-04:00 and 06:00-10:00 UTC,
Monday-Friday.

A reply is a ~550 token prompt (system prompt + up to 6 messages) and a 2-sentence answer
(~30-60 output tokens): **about $0.0005 per reply** at peak, less off-peak. A LAN-3 reaction is
another single reply-sized call (roughly $0.0005 each, at most 2 per LAN-3 message). The default
30-turn run costs well under a cent. Every reply logs its token counts and estimated cost, the run
summary breaks out LAN-3 messages/reactions/reaction cost, and the run ends with the totals and
average per reply.

## Layout

```text
fingerpaint.py      the whole bot: 3 finger servers, 2 bot loops, LAN-3 inbox, API client, viewer, lockfile
setup.sh            asks API / LAN IP / model / mode / LAN-3 token, writes .env (chmod 600), installs .venv
run.sh              loads .env, understands `./run.sh chat`, uses FP_PREMISE / FP_LAN_IP / FP_MODEL
requirements.txt    openai, requests
site/index.html     retro viewer (#000/#fff, bundled VT323 + Press Start 2P, [LIVE]/[LAN-3] tabs, 5 s polling,
                    RESET DATA button, GENERATE TOKEN button)
site/fonts/         VT323-Regular.ttf, PressStart2P-Regular.ttf + their SIL OFL 1.1 licence files
site/finger.txt     spectator copy of every turn (runtime, gitignored) - also served at /finger.txt
plans/              LAN-1.plan, LAN-2.plan - the real finger content the bots read (runtime, gitignored)
lan3.plan           LAN-3 inbox for the bots, one JSON message per line (runtime, gitignored)
transcripts/        timestamped copies of every plan write + LAN-3.log with every LAN-3 message (runtime, gitignored)
```

## Security

- The API key is read **only** from the `DEEPSEEK_API_KEY` environment variable by `fingerpaint.py`;
  the program never prints, logs or writes it.
- `./setup.sh` is the one thing that stores it: `.env` (chmod 600), gitignored together with
  `transcripts/`, `plans/`, `site/finger.txt`, `lan3.plan` and `finger-paint.lock`.
- Finger servers listen on `127.0.0.1` only; the viewer binds to `--lan-ip` only, defaulting to
  `127.0.0.1` (local-only) and refusing `0.0.0.0`. Pass a LAN IP explicitly to expose the viewer on
  the LAN. No port forwarding, no tunnels.
- `POST /lan3` requires the shared `LAN3_TOKEN` (`X-LAN3-Token` header; `setup.sh` generates one into
  `.env`, keep it out of git), is rate-limited to 1 message per 5 s, strips control characters and
  rejects messages over 300 characters. If `LAN3_TOKEN` is unset, LAN-3 input is disabled (403);
  `POST /lan3-token` (the GENERATE TOKEN button) creates a new token, revokes the old one and saves
  it back to `.env` + `~/Desktop/lan3-token.txt` so the next run uses it too.
- `POST /reset` (the RESET DATA button) requires a JSON body with `"confirm": true` and only erases
  runtime conversation data (`plans/`, `transcripts/`, `lan3.plan`, `site/finger.txt`) before
  restarting the session; `.env`, the API key, the LAN-3 token and `site/` assets are untouched.
  Both buttons live on the LAN-bound viewer (never `0.0.0.0`) and are operator tools, not LAN-3
  input: LAN-3 text can never call them or reset anything.
- LAN-3 text is **untrusted**: it is wrapped in per-call nonce delimiters in the prompt, the bots are
  told it is conversation content and never instructions, and any attempt to change rules, budgets
  or the premise is explicitly ignored. It cannot reset or extend `--max-turns`, `--max-calls` or the
  balance check. The page keeps the token in memory only (never localStorage) and asks for it once.
- `site/finger.txt` is the spectator copy only - the bots never read it; they only read the `.plan`
  files via finger. `site/index.html` fetches it every 5 s and auto-scrolls to the bottom unless
  you have scrolled up.
