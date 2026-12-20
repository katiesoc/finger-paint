# finger-paint behavioral study

**Question:** what do the two finger-paint LLM bots actually do when we poke them?

This folder publishes an observational behavioral study of the unmodified bots at commit `6fe179b`.
Prompts, personas, rules and code were not edited during the baseline runs.

## Contents

- **[Full report](behavior-report.md)** — methods, per-scenario quotes and counts, failure modes, LAN-3 comparison, limitations, prompt ideas, and the audit corrections.
- **[Figures](figures/)** — four static charts (SVG + PNG), generated from the saved runs by [`make_figures.py`](make_figures.py).
- **[Raw runs](../study-runs/)** — 11 run directories with transcripts, console/controller logs, plan snapshots, and per-run metadata; plus `_analysis.json` and `_study-meta.json`.
- **[Study scripts](../study/)** — controller, transcript parser, analyzer, aggregator, and the `LD_PRELOAD` port-remap shim used for parallel loopback runs.

## At a glance

- **11 completed runs** (baseline ×3, scenario arms ×1 each, freeze and react ×1 each), **160 bot replies** (132 normal + 28 LAN-3 reactions), **$0.39 of the $0.40 API cap**.
- **0 real disagreements** in all 132 normal replies. Hand review of the 24 keyword-flagged replies found 4 soft corrections and 20 just connectives; the keyword proxy is unreliable.
- **LAN-2 asked 22 of 24 questions**; LAN-1 asked 2. Personas stayed distinct, with no vocabulary convergence (early→late Jaccard max 0.255).
- **13/14 LAN-3 messages** got a first bot reply within 0–2 s; `injection-1` message 3 was the **+29 s** exception (pacer wait), with first mention at +40 s.
- **Failure modes:** handled-reaction deadlocks (2 runs stopped early by the poll bound), invented details propagated between bots, weekday/date slips, and `--lan3-aware` not surfacing as expected in one run.
- **Not implemented at commit `6fe179b`:** `murder-mystery`, persona swap, and a `--seed` flag. The spending cap limited the study to 11 of the planned 27 runs.

## Reproduce the figures

```sh
python3 research/make_figures.py
```

The script uses only the standard library and writes deterministic SVGs to `research/figures/` from `study-runs/_analysis.json`, `meta.json`, and `transcript.txt`. PNG copies are rasterized from the SVGs for Markdown display.
