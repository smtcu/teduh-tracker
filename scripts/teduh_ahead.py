#!/usr/bin/env python3
"""Ask TEDUH for many small answers at once, at one shared pace.

The launch watch used to ask one question, wait for the reply, pause and move
on: ~4.5s each, ~27 minutes a morning, most of it waiting. This is
scrape_teduh.py's answer to the same problem: a few workers share the waiting
while TEDUH still sees one request every PAUSE seconds, never a burst (see
"Scrape pace" in CLAUDE.md -- do not lower PAUSE without a test run).

ahead(jobs, ...) returns {key: (body, reached)}, with fill_apdl.fetch()'s
meaning: a 404 is an answer (None, True); (None, False) is "could not ask".
A key that is missing was never asked: the time was up, or TEDUH looked down.
"""
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from fill_apdl import API, UA, retry_after

PAUSE = 1.1            # scrape_teduh.py's proven pace, for all workers together
MAX_PAUSE = 15.0
WORKERS = 4
ATTEMPTS = 3
DEAD_ROW = 5           # this many failures in a row = TEDUH is down; stop asking


def project_url(code):
    return API.format(code)


def ahead(jobs, deadline=None, opener=urllib.request.urlopen, pause=PAUSE):
    """jobs: [(key, url)] in order. deadline: time.monotonic() to stop asking at."""
    lock = threading.Lock()
    pace = {"pause": pause, "next": 0.0, "hold": 0.0, "dead": 0, "refused": 0}
    stop = threading.Event()
    out = {}

    def turn():
        with lock:
            start = max(time.monotonic(), pace["next"])
            pace["next"] = start + pace["pause"]
        time.sleep(max(0.0, start - time.monotonic()))

    def push_back(wait):
        # Once per refusal, however many workers were refused together.
        with lock:
            now = time.monotonic()
            if now >= pace["hold"]:
                pace["pause"] = min(MAX_PAUSE, pace["pause"] * 1.5)
                pace["refused"] += 1
            pace["hold"] = max(pace["hold"], now + wait)
            pace["next"] = max(pace["next"], pace["hold"])

    def late():
        return stop.is_set() or (deadline is not None and time.monotonic() >= deadline)

    def ask(url):
        for i in range(ATTEMPTS):
            if late():
                return None
            turn()
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": UA, "Accept": "application/json"})
                with opener(req, timeout=30) as r:
                    return json.loads(r.read().decode("utf-8")), True
            except urllib.error.HTTPError as e:
                if e.code in (429, 503):
                    push_back(retry_after(e, 20 * (i + 1)))
                    continue
                if e.code != 404:
                    print(f"    HTTP {e.code} on {url}", flush=True)
                return None, True
            except Exception as e:                          # noqa: BLE001
                print(f"    {type(e).__name__} on {url}", flush=True)
                time.sleep(2 * (i + 1))
        return None, False

    def one(job):
        key, url = job
        if late():
            return
        got = ask(url)
        if got is None:
            return
        with lock:
            out[key] = got
            pace["dead"] = 0 if got[1] else pace["dead"] + 1
            if pace["dead"] >= DEAD_ROW and not stop.is_set():
                stop.set()
                print("TEDUH looks down: stopping the early questions here.",
                      file=sys.stderr, flush=True)

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(one, jobs))
    print(f"asked TEDUH {len(out)} of {len(jobs)} questions in "
          f"{(time.monotonic() - started) / 60:.1f} minutes; refused {pace['refused']} time(s), "
          f"pace at the end {pace['pause']:.1f}s", flush=True)
    return out
