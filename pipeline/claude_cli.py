"""Runs Claude Code headless (claude -p), locked down to one job folder.

Transcripts are outside text, so the run gets no web, no shell, no connectors and no personal settings:
it can only read and write files inside its own job folder.
"""

import glob
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .store import ROOT


def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
OURS = ("CLAUDE_MODEL", "CLAUDE_PATH")


def find_claude():
    for c in (os.environ.get("CLAUDE_PATH"), shutil.which("claude"), str(Path.home() / ".local/bin/claude.exe")):
        if c and Path(c).exists():
            return c
    bundled = sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Claude-Data\*\claude-code\*\*\claude.exe")), key=os.path.getmtime)
    return bundled[-1] if bundled else None


def _clean_env():
    """Without the variables of a Claude session we may have been started from, and without our own keys."""
    return {k: v for k, v in os.environ.items()
            if not k.startswith(("CLAUDE", "ANTHROPIC", "RESEND")) and k not in OURS}


def run(job_dir: Path, prompt: str, on_step=lambda text: None):
    """Returns {minutes, model, cost_usd, turns}. Raises RuntimeError if Claude fails or takes too long."""
    claude = find_claude()
    if not claude:
        raise RuntimeError("Claude Code was not found. Install it, or set CLAUDE_PATH in .env")
    minutes = int(os.environ.get("MAX_MINUTES", "40"))
    cmd = [claude, "-p", "--restricted", "--safe-mode", "--strict-mcp-config", "--tools", "Read,Write,Edit",
           "--permission-mode", "acceptEdits", "--permission-prompts", "none", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    if os.environ.get("CLAUDE_MODEL"):
        cmd += ["--model", os.environ["CLAUDE_MODEL"]]
    start, result, model, timed_out = time.time(), None, None, threading.Event()
    with open(job_dir / "worker.log", "a", encoding="utf-8", errors="replace") as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", cwd=job_dir, env=_clean_env())

        def stop():
            timed_out.set()
            p.kill()
        timer = threading.Timer(minutes * 60, stop)  # works even if Claude goes silent
        timer.start()
        try:
            try:
                p.stdin.write(prompt)
                p.stdin.close()
            except OSError:
                pass  # it exited at once; its message is read below
            for line in p.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    log.write(line)
                    continue
                if ev.get("type") == "system" and ev.get("subtype") == "init":
                    model = ev.get("model")
                    log.write(f"model {model} | tools {ev.get('tools')} | connectors {ev.get('mcp_servers')}\n")
                elif ev.get("type") == "assistant":
                    for c in (ev.get("message") or {}).get("content") or []:
                        if c.get("type") == "tool_use":
                            step = f"{c.get('name')} {Path((c.get('input') or {}).get('file_path', '')).name}"
                            log.write(f"[{(time.time() - start) / 60:5.1f} min] {step}\n")
                            log.flush()
                            on_step(step)
                elif ev.get("type") == "result":
                    result = ev
            p.wait()
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
        if result:
            log.write(f"result: {str(result.get('result', ''))[-1500:]}\n"
                      f"cost (if billed by API): ${result.get('total_cost_usd')} | turns {result.get('num_turns')}\n")
    if timed_out.is_set():
        raise RuntimeError(f"Claude took longer than {minutes} minutes and was stopped")
    if p.returncode != 0 or not result or result.get("is_error"):
        tail = (job_dir / "worker.log").read_text(encoding="utf-8", errors="replace")[-500:]
        raise RuntimeError(f"Claude exited with code {p.returncode}: {tail}")
    return {"minutes": round((time.time() - start) / 60, 1), "model": model,
            "cost_usd": result.get("total_cost_usd"), "turns": result.get("num_turns")}
