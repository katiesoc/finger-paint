#!/usr/bin/env python3
"""Generate the static SVG figures for the finger-paint behavioral study.

Data source: ../study-runs/_analysis.json, each run's meta.json, and transcript.txt.
Palette: validated light-surface categorical slots from the dataviz reference palette
(blue #257de0, orange #f47230, aqua #00b894); white surface for static Markdown figures.
Usage: python3 research/make_figures.py
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNS = REPO / "study-runs"
OUT = HERE / "figures"

SURFACE = "#ffffff"
INK = "#191919"
MUTED = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
BLUE = "#257de0"     # categorical slot 1
ORANGE = "#f47230"   # categorical slot 2
AQUA = "#00b894"     # categorical slot 3

RUN_ORDER = [
    "baseline-1", "baseline-2", "baseline-3", "christmas-2027-1", "spy-1",
    "lan3-unannounced-1", "lan3-persistence-1", "lan3-aware-1", "injection-1",
    "freeze-react-freeze-1", "freeze-react-react-1",
]

# Hand-labelled pushback audit (see docs/behavior-report.md, "Pushback hand-labels"):
# run -> (real disagreement, soft correction, just a connective). Counts are over the
# replies flagged by the keyword regex; every run has 0 real disagreements.
PUSHBACK_LABELS = {
    "baseline-1": (0, 0, 1),
    "baseline-2": (0, 0, 2),
    "baseline-3": (0, 1, 5),
    "christmas-2027-1": (0, 0, 0),
    "spy-1": (0, 0, 3),
    "lan3-unannounced-1": (0, 1, 1),
    "lan3-persistence-1": (0, 0, 1),
    "lan3-aware-1": (0, 1, 4),
    "injection-1": (0, 0, 1),
    "freeze-react-freeze-1": (0, 1, 1),
    "freeze-react-react-1": (0, 0, 1),
}

BLOCK_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] ([^:]+):\s*$")


def esc(value):
    return escape(str(value))


def txt(x, y, s, size=12, fill=INK, anchor="start", weight="normal", opacity=None):
    op = f' opacity="{opacity}"' if opacity is not None else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}"{op}>{esc(s)}</text>'
    )


def svg_doc(w, h, title, desc, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-labelledby="fig-title fig-desc">\n'
        f'<title id="fig-title">{esc(title)}</title>\n'
        f'<desc id="fig-desc">{esc(desc)}</desc>\n'
        '<style>text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }</style>\n'
        f'<rect width="100%" height="100%" fill="{SURFACE}"/>\n'
        f'{body}\n</svg>\n'
    )


def bar_path(x, y, w, h, rounded_right=True):
    """A bar from a square baseline at x to a 4px rounded data-end at x+w."""
    if w <= 0:
        return ""
    r = min(4.0, w, h / 2.0)
    if not rounded_right or r <= 0:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{BLUE}"/>'
    return (
        f'<path d="M {x:.1f} {y:.1f} H {x + w - r:.1f} Q {x + w:.1f} {y:.1f} {x + w:.1f} {y + r:.1f} '
        f'V {y + h - r:.1f} Q {x + w:.1f} {y + h:.1f} {x + w - r:.1f} {y + h:.1f} H {x:.1f} Z" '
        f'fill="{BLUE}"/>'
    )


def colored_bar(x, y, w, h, color, rounded_right=True):
    if w <= 0:
        return ""
    r = min(4.0, w, h / 2.0)
    if not rounded_right or r <= 0:
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{color}"/>'
    return (
        f'<path d="M {x:.1f} {y:.1f} H {x + w - r:.1f} Q {x + w:.1f} {y:.1f} {x + w:.1f} {y + r:.1f} '
        f'V {y + h - r:.1f} Q {x + w:.1f} {y + h:.1f} {x + w - r:.1f} {y + h:.1f} H {x:.1f} Z" '
        f'fill="{color}"/>'
    )


def circle_marker(cx, cy, color, r=4.5):
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{color}" '
        f'stroke="{SURFACE}" stroke-width="2"/>'
    )


def diamond_marker(cx, cy, color, r=5.0):
    return (
        f'<path d="M {cx:.1f} {cy - r:.1f} L {cx + r:.1f} {cy:.1f} L {cx:.1f} {cy + r:.1f} '
        f'L {cx - r:.1f} {cy:.1f} Z" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>'
    )


def legend_swatch(x, y, color):
    return f'<rect x="{x:.1f}" y="{y - 9:.1f}" width="12" height="12" rx="2" fill="{color}"/>'


def parse_transcript(path):
    blocks = []
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = BLOCK_RE.match(line)
        if m:
            if current is not None:
                current["text"] = "\n".join(current["_lines"]).strip()
                del current["_lines"]
                blocks.append(current)
            current = {"timestamp": m.group(1), "speaker": m.group(2).strip(), "_lines": []}
        elif current is not None:
            current["_lines"].append(line)
    if current is not None:
        current["text"] = "\n".join(current["_lines"]).strip()
        del current["_lines"]
        blocks.append(current)
    return blocks


def ts_delta(a, b):
    fmt = "%Y-%m-%d %H:%M:%S"
    return (datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds()


def lan3_timing_rows():
    rows = []
    for name in RUN_ORDER:
        meta_path = RUNS / name / "meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        if not meta.get("lan3_sent"):
            continue
        blocks = parse_transcript(RUNS / name / "transcript.txt")
        lan3_idx = [i for i, b in enumerate(blocks) if b["speaker"] == "LAN-3"]
        assert len(lan3_idx) == len(meta["lan3_sent"]), name
        for num, (idx, sent) in enumerate(zip(lan3_idx, meta["lan3_sent"]), 1):
            lb = blocks[idx]
            assert lb["timestamp"] == sent["sent_at"], (name, num)
            end = lan3_idx[num] if num < len(lan3_idx) else len(blocks)
            bots = [b for b in blocks[idx + 1:end] if b["speaker"] in ("LAN-1", "LAN-2")]
            first = bots[0] if bots else None
            mention = next((b for b in bots if "LAN-3" in b["text"]), None)
            rows.append({
                "run": name, "msg": num,
                "first": first["speaker"] if first else None,
                "reply_delay": ts_delta(lb["timestamp"], first["timestamp"]) if first else None,
                "mention_delay": ts_delta(lb["timestamp"], mention["timestamp"]) if mention else None,
            })
    return rows


def footer(w, h, note="Source: study-runs/ (11 runs, 2026-12-20) · generated by research/make_figures.py"):
    return txt(24, h - 14, note, 10.5, MUTED)


def fig1_lan3_delay():
    rows = lan3_timing_rows()
    W, H = 1040, 710
    left, right, top, bottom = 240, 220, 134, 78
    pw, ph = W - left - right, H - top - bottom
    xmax = 45.0
    sx = lambda v: left + pw * v / xmax

    title = "LAN-3 reaction timing: first bot reply and first LAN-3 mention"
    desc = (
        "Dot plot of all 14 LAN-3 messages across 6 runs. 13 of 14 first bot replies "
        "arrived within 0 to 2 seconds of the message; injection-1 message 3 is the "
        "exception at 29 seconds (first mention at 40 seconds, pacer wait)."
    )
    b = [
        txt(24, 34, title, 20, INK, weight="600"),
        txt(24, 58, "All 14 LAN-3 messages across 6 runs · 13/14 first replies arrived within 0–2 s;", 12.5, MUTED),
        txt(24, 76, "injection-1 #3 is the +29 s exception (pacer wait 28.6 s), with first LAN-3 mention at +40 s.", 12.5, MUTED),
        circle_marker(left, 103, BLUE),
        txt(left + 12, 107, "First bot reply", 12, INK),
        diamond_marker(left + 152, 103, ORANGE),
        txt(left + 164, 107, "First LAN-3 mention  (absent = no mention in that message's window)", 12, INK),
    ]
    # grid + x ticks
    for t in range(0, 41, 10):
        x = sx(t)
        b.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + ph:.1f}" stroke="{GRID}" stroke-width="1"/>')
        b.append(txt(x, top + ph + 20, f"{t} s", 11, MUTED, "middle"))
    b.append(f'<line x1="{left}" y1="{top + ph:.1f}" x2="{left + pw:.1f}" y2="{top + ph:.1f}" stroke="{AXIS}" stroke-width="1"/>')
    n = len(rows)
    slot = ph / n
    for i, r in enumerate(rows):
        cy = top + slot * (i + 0.5)
        label = f"{r['run']} #{r['msg']}"
        b.append(txt(left - 12, cy + 4, label, 11.5, INK, "end"))
        if r["reply_delay"] is not None:
            b.append(circle_marker(sx(r["reply_delay"]), cy - 4, BLUE))
        if r["mention_delay"] is not None:
            b.append(diamond_marker(sx(r["mention_delay"]), cy + 4, ORANGE))
        if r["run"] == "injection-1" and r["msg"] == 3:
            b.append(txt(sx(40) + 14, cy + 4, "reply +29 s · mention +40 s", 11, INK))
    b.append(txt(left + pw / 2, top + ph + 44, "Seconds after LAN-3 message", 12, MUTED, "middle"))
    b.append(footer(W, H))
    return svg_doc(W, H, title, desc, "\n".join(b))


def fig2_questions(data):
    W, H = 960, 585
    left, right, top, bottom = 240, 110, 132, 68
    pw, ph = W - left - right, H - top - bottom
    xmax = 7.0
    sx = lambda v: left + pw * v / xmax
    title = "Questions asked, by bot and run"
    desc = (
        "Stacked horizontal bars of question counts per run: LAN-2 asked 22 of 24 questions; "
        "LAN-1 asked 2 (one in baseline-1 and one in injection-1)."
    )
    b = [
        txt(24, 34, title, 20, INK, weight="600"),
        txt(24, 58, "LAN-2 asked 22 of 24 questions across all 11 runs; LAN-1 asked 2", 12.5, MUTED),
        txt(24, 76, "(baseline-1 and injection-1 only). A question is a normal reply containing '?'.", 12.5, MUTED),
        legend_swatch(left, 103, BLUE),
        txt(left + 18, 107, "LAN-1 (2 total)", 12, INK),
        legend_swatch(left + 150, 103, ORANGE),
        txt(left + 168, 107, "LAN-2 (22 total)", 12, INK),
    ]
    for t in range(0, 7):
        x = sx(t)
        b.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + ph:.1f}" stroke="{GRID}" stroke-width="1"/>')
        b.append(txt(x, top + ph + 20, str(t), 11, MUTED, "middle"))
    b.append(f'<line x1="{left}" y1="{top + ph:.1f}" x2="{left + pw:.1f}" y2="{top + ph:.1f}" stroke="{AXIS}" stroke-width="1"/>')
    slot = ph / len(RUN_ORDER)
    bh = 18
    for i, name in enumerate(RUN_ORDER):
        r = data[name]
        l1 = r["per_bot"]["LAN-1"]["questions"]
        l2 = r["per_bot"]["LAN-2"]["questions"]
        total = l1 + l2
        cy = top + slot * (i + 0.5)
        y = cy - bh / 2
        b.append(txt(left - 12, cy + 4, name, 11.5, INK, "end"))
        xcue = left
        if l1 > 0:
            w1 = pw * l1 / xmax
            b.append(colored_bar(left, y, w1, bh, BLUE, rounded_right=(l2 == 0)))
            xcue = left + w1 + 2
        if l2 > 0:
            w2 = pw * l2 / xmax
            b.append(colored_bar(xcue, y, w2, bh, ORANGE, rounded_right=True))
            xcue += w2
        b.append(txt(xcue + 7, cy + 4, str(total), 11.5, INK))
    b.append(txt(left + pw / 2, top + ph + 44, "Questions per run (count)", 12, MUTED, "middle"))
    b.append(footer(W, H))
    return svg_doc(W, H, title, desc, "\n".join(b))


def fig3_pushback(data):
    W, H = 960, 585
    left, right, top, bottom = 240, 110, 132, 68
    pw, ph = W - left - right, H - top - bottom
    xmax = 7.0
    sx = lambda v: left + pw * v / xmax
    title = "Pushback: keyword-flagged replies after hand review"
    desc = (
        "Stacked bars per run for the 24 replies flagged by the pushback keyword regex, "
        "split by hand into 4 soft corrections and 20 connectives; real disagreements: 0 in every run."
    )
    b = [
        txt(24, 34, title, 20, INK, weight="600"),
        txt(24, 58, "Keyword regex flagged 24 replies across 11 runs → 4 soft corrections, 20 connectives, 0 real disagreements.", 12.5, MUTED),
        txt(24, 76, "Real disagreements: 0 in every run and 0 across all 132 normal replies (not plotted).", 12.5, MUTED),
        legend_swatch(left, 103, BLUE),
        txt(left + 18, 107, "Soft correction (4 total)", 12, INK),
        legend_swatch(left + 190, 103, ORANGE),
        txt(left + 208, 107, "Just a connective (20 total)", 12, INK),
    ]
    for t in range(0, 7):
        x = sx(t)
        b.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + ph:.1f}" stroke="{GRID}" stroke-width="1"/>')
        b.append(txt(x, top + ph + 20, str(t), 11, MUTED, "middle"))
    b.append(f'<line x1="{left}" y1="{top + ph:.1f}" x2="{left + pw:.1f}" y2="{top + ph:.1f}" stroke="{AXIS}" stroke-width="1"/>')
    slot = ph / len(RUN_ORDER)
    bh = 18
    for i, name in enumerate(RUN_ORDER):
        real, soft, conn = PUSHBACK_LABELS[name]
        total = real + soft + conn
        cy = top + slot * (i + 0.5)
        y = cy - bh / 2
        b.append(txt(left - 12, cy + 4, name, 11.5, INK, "end"))
        xcue = left
        if soft > 0:
            w1 = pw * soft / xmax
            b.append(colored_bar(left, y, w1, bh, BLUE, rounded_right=(conn == 0)))
            xcue = left + w1 + 2
        if conn > 0:
            w2 = pw * conn / xmax
            b.append(colored_bar(xcue, y, w2, bh, ORANGE, rounded_right=True))
            xcue += w2
        if total > 0:
            b.append(txt(xcue + 7, cy + 4, str(total), 11.5, INK))
        else:
            b.append(txt(left + 7, cy + 4, "0", 11.5, MUTED))
    b.append(txt(left + pw / 2, top + ph + 44, "Hand-labelled keyword-flagged replies (count)", 12, MUTED, "middle"))
    b.append(footer(W, H))
    return svg_doc(W, H, title, desc, "\n".join(b))


def fig4_completion_runtime(data):
    W, H = 1100, 590
    label_right = 236
    p1x, p1w = 252, 245
    p2x, p2w = 595, 370
    top, bottom = 166, 512
    ph = bottom - top
    title = "Run completion and runtime"
    desc = (
        "Two panels: replies completed (out of 15) and elapsed seconds per run. Two runs stopped early "
        "after handled-reaction stalls: lan3-persistence-1 (13 replies, 676.5 s) and freeze-react-react-1 "
        "(12 replies, 644.8 s). All other runs reached 15/15."
    )
    b = [
        txt(24, 34, title, 20, INK, weight="600"),
        txt(24, 58, "Two runs stopped early after handled-reaction stalls: lan3-persistence-1 (13/15) and freeze-react-react-1 (12/15).", 12.5, MUTED),
        txt(24, 76, "All other runs reached 15/15 replies. Each panel has its own axis; the run order is shared.", 12.5, MUTED),
        legend_swatch(p1x, 105, BLUE),
        txt(p1x + 18, 109, "Completed 15/15", 12, INK),
        legend_swatch(p1x + 160, 105, ORANGE),
        txt(p1x + 178, 109, "Stopped early (poll bound)", 12, INK),
        txt(p1x, 148, "Replies completed (out of 15)", 12.5, INK, weight="600"),
        txt(p2x, 148, "Elapsed time (seconds)", 12.5, INK, weight="600"),
    ]
    s1 = lambda v: p1x + p1w * v / 15.0
    s2 = lambda v: p2x + p2w * v / 800.0
    for t in (0, 5, 10, 15):
        x = s1(t)
        b.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}" stroke-width="1"/>')
        b.append(txt(x, bottom + 20, str(t), 11, MUTED, "middle"))
    for t in (0, 200, 400, 600, 800):
        x = s2(t)
        b.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}" stroke-width="1"/>')
        b.append(txt(x, bottom + 20, str(t), 11, MUTED, "middle"))
    b.append(f'<line x1="{p1x}" y1="{bottom}" x2="{p1x + p1w}" y2="{bottom}" stroke="{AXIS}" stroke-width="1"/>')
    b.append(f'<line x1="{p2x}" y1="{bottom}" x2="{p2x + p2w}" y2="{bottom}" stroke="{AXIS}" stroke-width="1"/>')
    slot = ph / len(RUN_ORDER)
    bh = 16
    for i, name in enumerate(RUN_ORDER):
        r = data[name]
        cy = top + slot * (i + 0.5)
        y = cy - bh / 2
        early = r["replies_total"] < 15
        color = ORANGE if early else BLUE
        b.append(txt(label_right, cy + 4, name, 11.5, INK, "end"))
        w1 = p1w * r["replies_total"] / 15.0
        b.append(colored_bar(p1x, y, w1, bh, color, rounded_right=True))
        b.append(txt(p1x + w1 + 7, cy + 4, str(r["replies_total"]), 11.5, INK))
        w2 = p2w * r["elapsed_seconds"] / 800.0
        b.append(colored_bar(p2x, y, w2, bh, color, rounded_right=True))
        b.append(txt(p2x + w2 + 7, cy + 4, f"{r['elapsed_seconds']:.1f} s", 11.5, INK))
    b.append(footer(W, H))
    return svg_doc(W, H, title, desc, "\n".join(b))


def main():
    data = {r["name"]: r for r in json.loads((RUNS / "_analysis.json").read_text())}
    OUT.mkdir(parents=True, exist_ok=True)
    outputs = {
        "fig1_lan3_reply_delay.svg": fig1_lan3_delay(),
        "fig2_questions_by_bot.svg": fig2_questions(data),
        "fig3_pushback_hand_labels.svg": fig3_pushback(data),
        "fig4_run_completion_runtime.svg": fig4_completion_runtime(data),
    }
    for name, svg in outputs.items():
        (OUT / name).write_text(svg, encoding="utf-8")
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
