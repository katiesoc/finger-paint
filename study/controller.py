#!/usr/bin/env python3
"""Run one finger-paint study session in an isolated work copy.

Executed inside a private network namespace (so loopback ports 7979-7981/3333
do not collide with other concurrent study runs). Reads a JSON config file,
copies the unmodified finger-paint code into a scratch directory, runs one
session with --max-turns/--max-calls/--sleep, sends scheduled LAN-3 messages
through the viewer's POST /lan3, saves raw transcripts under study-runs/ and
removes the scratch copy (including its .env copy) afterwards.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcript import get_balance, parse_env, parse_transcript_file, reply_blocks  # noqa: E402

BANNER = "=== FINGER-PAINT :: LAN-1 <-> LAN-2 ===\n"


def prepare_workdir(src: Path, work: Path) -> None:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, mode=0o700)
    # copy only what the app needs; keep runtime data clean for this run
    for name in ("fingerpaint.py", "run.sh", ".env"):
        shutil.copy2(src / name, work / name)
    os.chmod(work / ".env", 0o600)
    shutil.copytree(src / "site", work / "site")
    (work / "plans").mkdir()
    (work / "transcripts").mkdir()
    (work / "site" / "finger.txt").write_text(BANNER, encoding="utf-8")
    for leftover in ("lan3.plan", "finger-paint.lock"):
        p = work / leftover
        if p.exists() or p.is_symlink():
            p.unlink()
    # reuse the existing venv rather than copying it
    venv_link = work / ".venv"
    if venv_link.exists() or venv_link.is_symlink():
        venv_link.unlink()
    venv_link.symlink_to((src / ".venv").resolve())


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


def post_lan3(port: int, token: str, text: str):
    data = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/lan3",
        data=data,
        headers={"Content-Type": "application/json", "X-LAN3-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            body = {}
        return e.code, body


def main():
    cfg_path = Path(sys.argv[1])
    cfg = json.loads(cfg_path.read_text())
    src = Path(cfg["src_dir"])
    work = Path(cfg["work_dir"])
    out = Path(cfg["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    scenario = cfg["scenario"]
    run_no = cfg["run"]
    started_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.time()
    meta = {
        "scenario": scenario,
        "run": run_no,
        "premise": cfg["premise"],
        "extra_args": cfg.get("extra_args", []),
        "max_turns": cfg["max_turns"],
        "max_calls": cfg["max_calls"],
        "sleep": cfg["sleep"],
        "lan3_messages_planned": cfg.get("messages", []),
        "code_commit": cfg.get("code_commit", ""),
        "started": started_iso,
        "balance_before": None,
        "balance_after": None,
        "lan3_sent": [],
        "exit_code": None,
        "timed_out": False,
        "skipped": None,
        "error": None,
    }
    env_orig = parse_env(src / ".env")
    key = env_orig.get("DEEPSEEK_API_KEY", "")
    token = env_orig.get("LAN3_TOKEN", "")
    meta["balance_before"] = get_balance(key)
    if meta["balance_before"].get("error") or not meta["balance_before"].get("is_available", False):
        meta["skipped"] = "balance check failed or is_available=false before run"
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        return
    start_balance = float(cfg.get("study_start_balance", meta["balance_before"]["total_balance"]))
    cap = float(cfg.get("study_cap_usd", 0.40))
    already_spent = start_balance - float(meta["balance_before"].get("total_balance", 0.0))
    if already_spent >= cap:
        meta["skipped"] = f"study spending cap reached ({already_spent:.4f} >= {cap:.2f})"
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        return

    command = [
        "./run.sh",
        "--premise", cfg["premise"],
        "--max-turns", str(cfg["max_turns"]),
        "--max-calls", str(cfg["max_calls"]),
        "--sleep", str(cfg["sleep"]),
        "--lan-ip", "127.0.0.1",
        "--viewer-port", str(cfg.get("viewer_port", 3333)),
    ] + list(cfg.get("extra_args", []))
    meta["command"] = " ".join(command)

    proc = None
    console_handle = None
    try:
        prepare_workdir(src, work)
        console_path = work / "console.log"
        console_handle = console_path.open("wb")
        run_env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        if cfg.get("shim"):
            prev = run_env.get("LD_PRELOAD", "")
            run_env["LD_PRELOAD"] = cfg["shim"] + ((":" + prev) if prev else "")
            run_env["FP_PORT_OFFSET"] = str(cfg.get("port_offset", 0))
        proc = subprocess.Popen(
            command, cwd=str(work), stdout=console_handle, stderr=subprocess.STDOUT,
            env=run_env,
        )
        transcript_path = work / "site" / "finger.txt"
        pending = list(cfg.get("messages", []))
        sent = meta["lan3_sent"]
        last_send = 0.0
        viewer_ready = False
        timeout = float(cfg.get("timeout", 900))
        while True:
            rc = proc.poll()
            blocks = parse_transcript_file(transcript_path)
            replies = len(reply_blocks(blocks))
            if not viewer_ready and pending:
                viewer_ready = port_open(int(cfg.get("viewer_port", 3333)))
            if viewer_ready and pending and token:
                while pending and replies >= int(pending[0]["trigger_reply"]):
                    msg = pending[0]
                    # LAN-3 rate limit is 1 message / 5 s; keep a little margin
                    gap = 5.2 - (time.monotonic() - last_send)
                    if gap > 0:
                        time.sleep(gap)
                    status, body = post_lan3(int(cfg.get("viewer_port", 3333)), token, msg["text"])
                    attempts = 0
                    while status == 429 and attempts < 4:
                        wait = float(body.get("retry_after", 5.0)) + 0.3
                        time.sleep(wait)
                        status, body = post_lan3(int(cfg.get("viewer_port", 3333)), token, msg["text"])
                        attempts += 1
                    sent.append({
                        "trigger_reply": msg["trigger_reply"],
                        "label": msg.get("label", ""),
                        "text": msg["text"],
                        "status": status,
                        "response_time": body.get("time"),
                        "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "replies_at_send": replies,
                    })
                    if status in (200, 201):
                        last_send = time.monotonic()
                        pending.pop(0)
                    else:
                        meta["error"] = f"LAN-3 POST failed: HTTP {status} {body}"
                        break
            if rc is not None:
                break
            if time.time() - t0 > timeout:
                meta["timed_out"] = True
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except Exception:  # noqa: BLE001
                    pass
                break
            time.sleep(0.25)
        rc = proc.poll()
        if rc is None:
            rc = proc.wait(timeout=5)
        meta["exit_code"] = rc
        if console_handle is not None:
            console_handle.close()
            console_handle = None
        # small pause so balance reflects the last request
        time.sleep(1.0)
        meta["balance_after"] = get_balance(key)
        meta["elapsed_seconds"] = round(time.time() - t0, 1)
        final_blocks = parse_transcript_file(transcript_path)
        meta["bot_replies"] = len(reply_blocks(final_blocks))
        meta["transcript_blocks"] = len(final_blocks)

        # archive raw artifacts
        transcript_out = out / "transcript.txt"
        shutil.copy2(transcript_path, transcript_out)
        if console_path.exists():
            shutil.copy2(console_path, out / "console.log")
        if (work / "transcripts").is_dir():
            shutil.copytree(work / "transcripts", out / "plan-transcripts", dirs_exist_ok=True)
        if (work / "transcripts" / "LAN-3.log").exists():
            shutil.copy2(work / "transcripts" / "LAN-3.log", out / "LAN-3.log")
        if (work / "plans").is_dir():
            shutil.copytree(work / "plans", out / "final-plans", dirs_exist_ok=True)
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        print(f"DONE {scenario}-{run_no} exit={meta['exit_code']} replies={meta['bot_replies']} "
              f"balance={meta['balance_before'].get('total_balance')}->{meta['balance_after'].get('total_balance')} "
              f"elapsed={meta['elapsed_seconds']}s", flush=True)
    except Exception as exc:  # noqa: BLE001
        meta["error"] = f"{type(exc).__name__}: {exc}"
        try:
            if proc is not None and proc.poll() is None:
                proc.kill()
        except Exception:  # noqa: BLE001
            pass
        if console_handle is not None:
            try:
                console_handle.close()
            except Exception:  # noqa: BLE001
                pass
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
        print(f"FAILED {scenario}-{run_no}: {meta['error']}", flush=True)
        raise
    finally:
        # never leave the copied .env (API key) or scratch files behind
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
