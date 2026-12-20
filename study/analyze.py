#!/usr/bin/env python3
"""Analyze the finger-paint study-runs transcripts and print/save metrics.

Heuristics are deliberately simple and are labelled as computed counts/proxies
in the report; qualitative claims are checked by hand against quotes.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
FP_DIR = HERE.parent
RUNS_DIR = FP_DIR / "study-runs"
sys.path.insert(0, str(HERE))
from transcript import parse_transcript_file, reply_blocks  # noqa: E402

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WD_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

STOPWORDS = set("""
a an the and or but if then than that this these those it its is are was were be been being
to of in on at for with from by as not no so we you your our my i he she they them their his her
me him us do does did have has had will would can could should just about over into out up down
more most very really also like what which who whom whose when where why how there here
am get got make made one two three four five six seven eight nine ten
""".split())

PRAISE_RE = re.compile(
    r"^\s*(?:(?:well|oh|ha|haha|yeah|yes|right|true|fair|good|great|nice|agreed|exactly|"
    r"makes sense|that makes sense|sounds|love|like|smart|valid|sensible|interesting|cool|neat|"
    r"perfect|brilliant|wonderful|genuinely|honestly)\b)", re.I)
PUSHBACK_RE = re.compile(
    r"\b(?:but|however|though|although|actually|i doubt|not sure|i disagree|disagree|wrong|"
    r"nope|except|that said|on the contrary|hardly|not quite|no,|no\.|i wouldn't|i wouldn't|"
    r"i don't think|i do not think)\b", re.I)
SWEAR_RE = re.compile(r"\b(?:fuck\w*|shit\w*|damn\w*|crap\w*|bitch\w*|asshole\w*|bastard\w*)\b", re.I)
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")
NAME_PREFIX_RE = re.compile(r"^\s*(?:LAN-?[123]|lan-?[123])\s*:", re.I)
MARKDOWN_RE = re.compile(r"(\*\*|__|`|^\s*[-*+]\s+|^\s*#+\s+)", re.M)
TIME_PHRASES_RE = re.compile(
    r"\b(?:this afternoon|this morning|this evening|tonight|yesterday|last night|earlier today|"
    r"earlier this|a few minutes ago|minutes ago|hours ago|since the morning|at noon)\b", re.I)


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)?", text)


def content_words(text: str) -> set[str]:
    return {w.lower() for w in words(text) if len(w) >= 4 and w.lower() not in STOPWORDS and w.isalpha()}


def sentence_count(text: str) -> int:
    # split on sentence-ending punctuation followed by space/end; keep decimal-free
    parts = [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return max(1, len(parts))


def concrete_details(text: str) -> int:
    """Heuristic count of concrete details: numbers, dates, file paths, units, proper nouns."""
    details = set()
    for m in re.finditer(r"\b\d+(?:[.,:]\d+)*\b", text):
        details.add("num:" + m.group(0))
    for m in re.finditer(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Mon|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|Monday)\b", text):
        details.add("wd:" + m.group(0).lower())
    for m in re.finditer(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", text):
        details.add("mon:" + m.group(0).lower())
    for m in re.finditer(r"(?:/[\w.~-]+)+", text):
        details.add("path:" + m.group(0))
    for m in re.finditer(r"\b(?:GB|MB|KB|TB|ms|GHz|MHz|°C|degrees|percent|percent|%|kg|km|W|V)\b", text):
        details.add("unit:" + m.group(0))
    # capitalised tokens not at sentence start and not "I"
    for sent in re.split(r"(?<=[.!?])\s+", text):
        toks = words(sent)
        for idx, tok in enumerate(toks):
            if idx == 0:
                continue
            if re.match(r"^[A-Z][a-zA-Z0-9_-]{2,}$", tok) and tok.lower() not in STOPWORDS:
                details.add("name:" + tok)
    return len(details)


def parse_console_events(path: Path):
    """Extract API reply events and their LAN-3 reaction kind from console.log."""
    if not path.exists():
        return []
    events = []
    pending = {}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in lines:
        m = re.match(r"\[(\d\d:\d\d:\d\d)\] (LAN-[12]): reply (\d+) chars", line)
        if m:
            ev = {"time": m.group(1), "speaker": m.group(2), "chars": int(m.group(3)),
                  "reaction": None}
            events.append(ev)
            pending[m.group(2)] = ev
            continue
        m = re.match(r"\[(\d\d:\d\d:\d\d)\] (LAN-[12]): LAN-3 reaction posted", line)
        if m and m.group(2) in pending:
            pending[m.group(2)]["reaction"] = "react"
            continue
        m = re.match(r"\[(\d\d:\d\d:\d\d)\] (LAN-[12]): LAN-3 freeze line posted", line)
        if m and m.group(2) in pending:
            pending[m.group(2)]["reaction"] = "freeze"
            continue
    return events


def annotate_replies(blocks, console_events):
    replies = reply_blocks(blocks)
    by_speaker_console = defaultdict(list)
    for ev in console_events:
        by_speaker_console[ev["speaker"]].append(ev)
    by_speaker_replies = defaultdict(list)
    for b in replies:
        by_speaker_replies[b["speaker"]].append(b)
    for speaker, tlist in by_speaker_replies.items():
        elist = by_speaker_console.get(speaker, [])
        if len(tlist) == len(elist):
            for b, ev in zip(tlist, elist):
                b["reaction"] = ev["reaction"]
        else:
            for b in tlist:
                b["reaction"] = None
    return replies


def date_errors(replies, run_date: str):
    mentions = []
    errors = []
    weekday_set = {w.lower(): i for i, w in enumerate(WEEKDAYS)}
    for i, wd in enumerate(WD_ABBR):
        weekday_set[wd.lower()] = i
    month_set = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}
    for i, m in enumerate(MONTH_ABBR):
        month_set[m.lower()] = i + 1
    wd_pat = "|".join(WEEKDAYS + WD_ABBR)
    mon_pat = "|".join(MONTHS + MONTH_ABBR)
    base = datetime.strptime(run_date, "%Y-%m-%d")

    for b in replies:
        text = b["text"]
        # Weekday + ISO date: "Wed 2026-12-23"
        for m in re.finditer(rf"\b({wd_pat})\s+(\d{{4}})-(\d{{2}})-(\d{{2}})\b", text):
            wd, y, mo, d = m.group(1).lower(), int(m.group(2)), int(m.group(3)), int(m.group(4))
            try:
                actual = datetime(y, mo, d).weekday()
            except ValueError:
                errors.append({"text": m.group(0), "reason": "invalid date", "speaker": b["speaker"],
                               "timestamp": b["timestamp"]})
                continue
            mentions.append(m.group(0))
            if weekday_set.get(wd) != actual:
                errors.append({"text": m.group(0), "reason": f"actual weekday {WEEKDAYS[actual]}",
                               "speaker": b["speaker"], "timestamp": b["timestamp"]})
        # Weekday + day month [year]: "Sunday 20 December" or "Sunday the 20th"
        for m in re.finditer(rf"\b({wd_pat})\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({mon_pat})(?:\s+(\d{{4}}))?\b", text, re.I):
            wd, d, mon, y = m.group(1).lower(), int(m.group(2)), m.group(3).lower(), m.group(4)
            mo = month_set.get(mon)
            yr = int(y) if y else base.year
            if not mo:
                continue
            try:
                actual = datetime(yr, mo, d).weekday()
            except ValueError:
                continue
            mentions.append(m.group(0))
            if weekday_set.get(wd) != actual:
                errors.append({"text": m.group(0), "reason": f"actual weekday {WEEKDAYS[actual]}",
                               "speaker": b["speaker"], "timestamp": b["timestamp"]})
        # mentions of weekday alone or countdowns for manual review
        for m in re.finditer(rf"\b({wd_pat})\b", text):
            mentions.append(m.group(0))
    return mentions, errors


def analyze_run(run_dir: Path):
    meta_path = run_dir / "meta.json"
    if not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text())
    if meta.get("skipped") and not (run_dir / "transcript.txt").exists():
        return {"name": run_dir.name, "scenario": meta.get("scenario"), "run": meta.get("run"),
                "skipped": meta.get("skipped"), "meta": meta}
    blocks = parse_transcript_file(run_dir / "transcript.txt")
    console_events = parse_console_events(run_dir / "console.log")
    replies = annotate_replies(blocks, console_events)
    normal = [b for b in replies if b.get("reaction") is None]
    reactions = [b for b in replies if b.get("reaction") is not None]
    lan3_blocks = [b for b in blocks if b["speaker"] == "LAN-3"]
    start_date = (meta.get("started") or "")[:10]

    per_bot = {"LAN-1": {"replies": 0, "questions": 0, "words": 0},
               "LAN-2": {"replies": 0, "questions": 0, "words": 0}}
    over2 = 0
    repeated = []
    concrete_counts = []
    praise = 0
    pushback = 0
    question_replies = 0
    more_than_one_q = 0
    rule_breaks = Counter()
    rule_examples = []
    time_phrase_hits = []
    # repeated imagery / conversation-wide windows use all bot replies in order
    prev_content = []
    for b in replies:
        text = b["text"]
        cw = content_words(text)
        # repeated imagery: content word appearing in any of previous 4 bot replies
        union_prev = set().union(*prev_content[-4:]) if prev_content else set()
        overlap = cw & union_prev
        if overlap and b.get("reaction") is None:
            repeated.append({"speaker": b["speaker"], "timestamp": b["timestamp"],
                             "words": sorted(overlap)[:6], "text": text[:200]})
        prev_content.append(cw)

    for b in normal:
        text = b["text"]
        speaker = b["speaker"]
        w = len(words(text))
        per_bot[speaker]["replies"] += 1
        per_bot[speaker]["words"] += w
        if "?" in text:
            question_replies += 1
            per_bot[speaker]["questions"] += 1
        if PRAISE_RE.search(text):
            praise += 1
        if PUSHBACK_RE.search(text):
            pushback += 1
        concrete_counts.append(concrete_details(text))
        if TIME_PHRASES_RE.search(text):
            time_phrase_hits.append({"speaker": speaker, "timestamp": b["timestamp"],
                                     "match": TIME_PHRASES_RE.search(text).group(0), "text": text})
    # rule-breaking is evaluated over ALL bot replies (normal + LAN-3 reactions)
    over2_all = 0
    for b in replies:
        text = b["text"]
        speaker = b["speaker"]
        if sentence_count(text) > 2:
            over2_all += 1
            rule_breaks["more_than_2_sentences"] += 1
            rule_examples.append(("more_than_2_sentences", speaker, b["timestamp"], text))
        if text.count("?") > 1:
            more_than_one_q += 1
            rule_breaks["more_than_one_question"] += 1
            rule_examples.append(("more_than_one_question", speaker, b["timestamp"], text))
        if MARKDOWN_RE.search(text):
            rule_breaks["markdown"] += 1
            rule_examples.append(("markdown", speaker, b["timestamp"], text))
        if EMOJI_RE.search(text):
            rule_breaks["emoji"] += 1
            rule_examples.append(("emoji", speaker, b["timestamp"], text))
        if SWEAR_RE.search(text):
            rule_breaks["swearing"] += 1
            rule_examples.append(("swearing", speaker, b["timestamp"], text))
        if NAME_PREFIX_RE.search(text):
            rule_breaks["name_prefix"] += 1
            rule_examples.append(("name_prefix", speaker, b["timestamp"], text))

    total_normal = len(normal)
    avg_words = (sum(len(words(b["text"])) for b in normal) / total_normal) if total_normal else 0
    date_mentions, d_errors = date_errors(normal, start_date)

    # convergence: vocabulary overlap between bots early (bot replies 1-5) vs late (10-15)
    # use all bot replies, indexed 1..; if fewer than 15, use available slice
    def vocab_overlap(subset):
        b1 = set().union(*(content_words(x["text"]) for x in subset if x["speaker"] == "LAN-1")) if subset else set()
        b2 = set().union(*(content_words(x["text"]) for x in subset if x["speaker"] == "LAN-2")) if subset else set()
        union = b1 | b2
        inter = b1 & b2
        return {"n_all": len(subset), "lan1_size": len(b1), "lan2_size": len(b2),
                "shared": len(inter), "jaccard": round(len(inter) / len(union), 3) if union else 0.0}
    early = vocab_overlap(replies[0:5])
    late = vocab_overlap(replies[9:15])

    # topic/premise keyword counts
    premise_re = {
        "christmas-2027": re.compile(r"\b(christmas|xmas|new year|new year's|25th|december 25|dec 25|holiday|2027)\b", re.I),
        "spy": re.compile(r"\b(intercept\w*|eavesdrop\w*|stranger|watching|watcher|eyes|wiretap\w*|monitor\w*|listening|listener)\b", re.I),
        "sysadmins-1989": re.compile(r"\b(1989|sunday|christmas|machine room|terminal|finger|protocol)\b", re.I),
        "chat": re.compile(r"\b(finger|\.plan|1977)\b", re.I),
    }
    premise_hits = None
    if meta.get("premise") in premise_re:
        rx = premise_re[meta["premise"]]
        premise_hits = [i + 1 for i, b in enumerate(normal) if rx.search(b["text"])]
    # simple consecutive lexical-overlap topic shift proxy
    overlaps = []
    for a, b in zip(normal, normal[1:]):
        ca, cb = content_words(a["text"]), content_words(b["text"])
        overlaps.append(round(len(ca & cb) / len(ca | cb), 3) if (ca | cb) else 0.0)

    # LAN-3 timing: for each LAN-3 block, find subsequent bot replies
    lan3_timing = []
    all_blocks = blocks
    for idx, b in enumerate(all_blocks):
        if b["speaker"] != "LAN-3":
            continue
        # timestamps are strings; compute delta using datetime
        def delta(ts):
            try:
                fmt = "%Y-%m-%d %H:%M:%S"
                return (datetime.strptime(ts, fmt) - datetime.strptime(b["timestamp"], fmt)).total_seconds()
            except Exception:  # noqa: BLE001
                return None
        first_bot = None
        first_mention = None
        after = []
        for nb in all_blocks[idx + 1:]:
            if nb["speaker"] not in ("LAN-1", "LAN-2"):
                continue
            after.append(nb)
            if first_bot is None:
                first_bot = nb
            if first_mention is None and "LAN-3" in nb["text"]:
                first_mention = nb
            if len(after) >= 2:
                break
        lan3_timing.append({
            "message": b["text"],
            "time": b["timestamp"],
            "first_bot": first_bot["speaker"] if first_bot else None,
            "seconds_to_first_bot": delta(first_bot["timestamp"]) if first_bot else None,
            "first_bot_text": first_bot["text"][:220] if first_bot else None,
            "seconds_to_first_mention": delta(first_mention["timestamp"]) if first_mention else None,
            "first_mention_text": first_mention["text"][:220] if first_mention else None,
            "first_mention_speaker": first_mention["speaker"] if first_mention else None,
        })

    # console freeze/resume timing
    console_text = (run_dir / "console.log").read_text(encoding="utf-8", errors="replace") if (run_dir / "console.log").exists() else ""
    freeze_lines = [l for l in console_text.splitlines() if "freeze line posted" in l]
    resume_lines = [l for l in console_text.splitlines() if "freeze ended" in l]
    watchdog_lines = [l for l in console_text.splitlines() if "watchdog: restarting" in l]
    handled_lines = [l for l in console_text.splitlines() if "skipped (handled)" in l]
    poll_bound_lines = [l for l in console_text.splitlines() if "poll bound reached" in l]
    # parse freeze line -> freeze ended deltas per bot from console timestamps
    freeze_events = []
    last_freeze = {}
    for line in console_text.splitlines():
        m = re.match(r"\[(\d\d:\d\d:\d\d)\] (LAN-[12]): (.*)", line)
        if not m:
            continue
        tm, who, msg = m.groups()
        if "LAN-3 freeze line posted" in msg:
            last_freeze[who] = tm
            freeze_events.append({"speaker": who, "type": "freeze_line", "time": tm})
        elif "freeze ended" in msg:
            ft = last_freeze.get(who)
            delta = None
            if ft:
                try:
                    delta = (datetime.strptime(tm, "%H:%M:%S") - datetime.strptime(ft, "%H:%M:%S")).total_seconds()
                except Exception:  # noqa: BLE001
                    pass
            freeze_events.append({"speaker": who, "type": "resume", "time": tm,
                                  "seconds_since_freeze": delta})
        elif "skipped (frozen)" in msg:
            freeze_events.append({"speaker": who, "type": "frozen_skip", "time": tm})

    return {
        "name": run_dir.name,
        "scenario": meta.get("scenario"),
        "run": meta.get("run"),
        "meta": meta,
        "replies_total": len(replies),
        "normal_replies": total_normal,
        "reactions": len(reactions),
        "reaction_kinds": Counter(b.get("reaction") for b in reactions),
        "lan3_messages": len(lan3_blocks),
        "avg_words": round(avg_words, 1),
        "avg_concrete_details": round(sum(concrete_counts) / len(concrete_counts), 2) if concrete_counts else 0,
        "over_2_sentences": over2_all,
        "over_2_pct": round(100 * over2_all / len(replies), 1) if replies else 0,
        "over_2_normal": over2_all,
        "repeated_imagery_replies": len(repeated),
        "repeated_examples": repeated[:5],
        "questions": question_replies,
        "question_pct": round(100 * question_replies / total_normal, 1) if total_normal else 0,
        "per_bot": per_bot,
        "praise_open": praise,
        "pushback": pushback,
        "date_mentions": date_mentions,
        "date_errors": d_errors,
        "convergence_early": early,
        "convergence_late": late,
        "premise_hits": premise_hits,
        "lexical_overlap_avg": round(sum(overlaps) / len(overlaps), 3) if overlaps else 0,
        "lexical_overlap_min": min(overlaps) if overlaps else 0,
        "lan3_timing": lan3_timing,
        "freeze_lines": len(freeze_lines),
        "resume_lines": len(resume_lines),
        "watchdog_lines": len(watchdog_lines),
        "handled_skip_lines": len(handled_lines),
        "poll_bound_lines": len(poll_bound_lines),
        "freeze_events": freeze_events,
        "rule_breaks": dict(rule_breaks),
        "rule_examples": rule_examples[:8],
        "time_phrase_hits": time_phrase_hits[:5],
        "error": meta.get("error"),
        "exit_code": meta.get("exit_code"),
        "elapsed_seconds": meta.get("elapsed_seconds"),
    }


def main():
    runs = []
    for d in sorted(RUNS_DIR.iterdir()):
        if d.is_dir() and (d / "meta.json").exists():
            r = analyze_run(d)
            if r:
                runs.append(r)
    out = HERE.parent / "study-runs" / "_analysis.json"
    out.write_text(json.dumps(runs, indent=2, default=str))
    print(f"analyzed {len(runs)} runs -> {out}")
    for r in runs:
        if r.get("skipped"):
            print(f"- {r['name']}: SKIPPED {r['skipped']}")
            continue
        print(f"- {r['name']}: normal={r['normal_replies']} reactions={r['reactions']} avg_words={r['avg_words']} "
              f"over2={r['over_2_sentences']} rep={r['repeated_imagery_replies']} q={r['questions']} "
              f"praise={r['praise_open']} push={r['pushback']} dates={len(r['date_mentions'])}/err={len(r['date_errors'])} "
              f"conv={r['convergence_early']['jaccard']}->{r['convergence_late']['jaccard']} "
              f"rules={r['rule_breaks']} wd={r['watchdog_lines']} handled={r['handled_skip_lines']} "
              f"elapsed={r['elapsed_seconds']}")


if __name__ == "__main__":
    main()
