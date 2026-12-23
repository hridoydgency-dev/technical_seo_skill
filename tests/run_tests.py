#!/usr/bin/env python3
"""Run every test module at the same time, one process each, and print a combined summary.

    python tests/run_tests.py            all modules
    python tests/run_tests.py urls cli   only modules whose name contains one of the words
    python tests/run_tests.py --live     also run tests that need the public internet

Exit code 0 means every test passed.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parent
MODULE_TIMEOUT = 300


def run_module(name: str, live: bool) -> dict:
    started = time.monotonic()
    env = {**os.environ, "TSEO_LIVE_TESTS": "1" if live else "0", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        done = subprocess.run([sys.executable, "-m", "unittest", name], cwd=TESTS, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=MODULE_TIMEOUT)
        output, code = done.stdout + done.stderr, done.returncode
    except subprocess.TimeoutExpired:
        output, code = f"{name} did not finish within {MODULE_TIMEOUT} seconds", 1
    count = re.search(r"Ran (\d+) tests?", output)
    skipped = re.search(r"skipped=(\d+)", output)
    return {"name": name, "code": code, "output": output, "seconds": time.monotonic() - started,
            "tests": int(count.group(1)) if count else 0, "skipped": int(skipped.group(1)) if skipped else 0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*", help="run only modules whose name contains one of these words")
    parser.add_argument("--live", action="store_true", help="include tests that contact public websites")
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 2), help="parallel processes")
    args = parser.parse_args()
    names = sorted(path.stem for path in TESTS.glob("test_*.py"))
    if args.words:
        names = [name for name in names if any(word in name for word in args.words)]
    if not args.live:
        names = [name for name in names if name != "test_live"]
    if not names:
        print("no matching test modules (test_live needs --live)")
        return 2
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = list(pool.map(lambda name: run_module(name, args.live), names))
    for result in results:
        if result["code"]:
            print(f"\n===== {result['name']} =====\n{result['output']}")
    for result in results:
        note = f", {result['skipped']} skipped" if result["skipped"] else ""
        print(f"{'ok  ' if not result['code'] else 'FAIL'} {result['name']:<28} {result['tests']:>4} tests{note}  {result['seconds']:.1f}s")
    failed = [result["name"] for result in results if result["code"]]
    total, skipped = sum(result["tests"] for result in results), sum(result["skipped"] for result in results)
    print(f"\n{total} tests, {skipped} skipped, {len(failed)} module(s) failed, {time.monotonic() - started:.1f}s"
          + ("" if args.live else "\nTests against public websites were not run (--live)."))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
