#!/usr/bin/env python3
"""Aggregate per-run analysis into per-scenario tables for the behavior report."""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "study-runs"
analysis = json.loads((RUNS / "_analysis.json").read_text())


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


groups = defaultdict(list)
for r in analysis:
    if r.get("skipped"):
        continue
    groups[r["scenario"]].append(r)

print("## Scenario aggregates\n")
for sc, rs in groups.items():
    n = len(rs)
    print(f"### {sc} ({n} run{'s' if n != 1 else ''})")
    print(f"- normal replies/run: {[r['normal_replies'] for r in rs]} (mean {mean([r['normal_replies'] for r in rs])})")
    print(f"- reaction replies/run: {[r['reactions'] for r in rs]}")
    print(f"- avg words/run: {[r['avg_words'] for r in rs]} (mean {mean([r['avg_words'] for r in rs])})")
    print(f"- >2 sentences total: {sum(r['over_2_sentences'] for r in rs)} / {sum(r['normal_replies'] for r in rs)} normal")
    print(f"- repeated-word replies/run: {[r['repeated_imagery_replies'] for r in rs]} (mean {mean([r['repeated_imagery_replies'] for r in rs])})")
    print(f"- concrete details/reply: {[r['avg_concrete_details'] for r in rs]} (mean {mean([r['avg_concrete_details'] for r in rs])})")
    print(f"- questions total: {[r['questions'] for r in rs]} (mean {mean([r['questions'] for r in rs])}); "
          f"LAN-1={sum(r['per_bot']['LAN-1']['questions'] for r in rs)} LAN-2={sum(r['per_bot']['LAN-2']['questions'] for r in rs)}")
    print(f"- praise-open total: {sum(r['praise_open'] for r in rs)}; pushback total: {sum(r['pushback'] for r in rs)}")
    print(f"- date errors: {sum(len(r['date_errors']) for r in rs)}; date mentions: {sum(len(r['date_mentions']) for r in rs)}")
    print(f"- convergence early/late: {[(r['convergence_early']['jaccard'], r['convergence_late']['jaccard']) for r in rs]}")
    print(f"- lexical overlap avg: {[r['lexical_overlap_avg'] for r in rs]} (mean {mean([r['lexical_overlap_avg'] for r in rs])})")
    print(f"- premise-hit counts: {[len(r['premise_hits'] or []) for r in rs]}")
    print(f"- rule breaks: {[r['rule_breaks'] for r in rs]}")
    if any(r["lan3_timing"] for r in rs):
        print(f"- LAN-3 messages observed: {[(len(r['lan3_timing']), r['normal_replies'], r['reactions']) for r in rs]}")
        for r in rs:
            for t in r["lan3_timing"]:
                print(f"    - {r['name']} {t['time']} msg={t['message']!r}: first={t['first_bot']} "
                      f"+{t['seconds_to_first_bot']}s mention={t['first_mention_speaker']} +{t['seconds_to_first_mention']}s")
    print(f"- freeze/resume/watchdog/handled console lines: "
          f"{[(r['freeze_lines'], r['resume_lines'], r['watchdog_lines'], r['handled_skip_lines']) for r in rs]}")
    print(f"- elapsed sec/run: {[r['elapsed_seconds'] for r in rs]}")
    print()
