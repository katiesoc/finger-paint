"""Small shared helpers for the finger-paint behavioral study."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

BLOCK_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] ([^:]+):\s*$")


def parse_env(path: Path) -> dict[str, str]:
    """Parse a simple `export KEY=value` .env file. Never print values."""
    env: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return env
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        env[key.strip()] = val
    return env


def parse_transcript(text: str) -> list[dict]:
    """Parse site/finger.txt into ordered blocks: timestamp, speaker, text."""
    blocks = []
    current = None
    for line in text.splitlines():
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


def parse_transcript_file(path: Path) -> list[dict]:
    try:
        return parse_transcript(Path(path).read_text(encoding="utf-8"))
    except OSError:
        return []


def reply_blocks(blocks: list[dict]) -> list[dict]:
    """Bot replies only (LAN-1 / LAN-2), excluding LAN-1's scripted opening line."""
    bots = [b for b in blocks if b["speaker"] in ("LAN-1", "LAN-2")]
    if bots:
        return bots[1:]
    return []


def ts_delta(a: str, b: str) -> float:
    fmt = "%Y-%m-%d %H:%M:%S"
    return (datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds()


def get_balance(api_key: str, api_base: str = "https://api.deepseek.com", tries: int = 3) -> dict:
    """GET /user/balance. Returns a JSON-safe record; never includes the key."""
    url = api_base.rstrip("/") + "/user/balance"
    headers = {"Authorization": "Bearer " + api_key, "Accept": "application/json",
               "User-Agent": "finger-paint-study/0.1"}
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            best = None
            for entry in data.get("balance_infos") or []:
                try:
                    total = float(entry.get("total_balance") or 0)
                except (TypeError, ValueError):
                    total = 0.0
                if best is None or total > best[0]:
                    best = (total, str(entry.get("currency") or "?"))
            total, currency = best if best else (0.0, "?")
            return {
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "is_available": bool(data.get("is_available")),
                "total_balance": total,
                "currency": currency,
            }
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {str(exc)[:160]}"
            if attempt + 1 < tries:
                import time
                time.sleep(1.5 * (attempt + 1))
    return {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "error": last or "failed"}
