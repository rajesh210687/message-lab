"""Append-only JSONL logger: one line per AI call."""
import json
import threading
import time
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "runs.jsonl"
_lock = threading.Lock()   # the panel logs from several threads; one line must never interleave with another


def log_call(step, brief_id=None, run_id=None, model=None, prompt=None, response=None,
             input_tokens=None, output_tokens=None, latency_s=None, **extra):
    """Write one JSON line describing a single AI call."""
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "step": step,
        "run_id": run_id,
        "brief_id": brief_id,
        "model": model,
        "prompt": prompt,
        "response": response,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_s": latency_s,
        **extra,
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _lock:
        LOG_PATH.parent.mkdir(exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line)
    return record
