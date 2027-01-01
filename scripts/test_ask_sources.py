#!/usr/bin/env python3
"""Live 10-question regression test for Ask the archive source selection.

Checks that cited source cards are only the stories the model used (no whole-word
false positives like Shockley for shock, no padding, no Clove Island for Partition),
and that two topics absent from the archive say so with zero sources.

Usage:
    python scripts/test_ask_sources.py
    python scripts/test_ask_sources.py --base-url http://localhost:8788
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

ANSWERABLE = [
    {
        "q": "What did the 1973 oil shock do to India?",
        "must": ["Price of a Barrel"],
        "forbid": ["Shockley", "Surat"],
    },
    {
        "q": "Which Indian companies changed their business after Partition?",
        "must": ["Hawkins"],
        "forbid": ["Clove Island"],
    },
    {
        "q": "Why did Parle sell Thums Up?",
        "must": ["Parle: The Great Indian Fizz"],
        "forbid": [],
    },
    {
        "q": "What was the licence raj?",
        "must": ["How Hindustan Lever Survived the Licence Raj"],
        "forbid": [],
    },
    {
        "q": "How did Tiruppur become a knitwear town?",
        "must": ["Tiruppur"],
        "forbid": [],
    },
    {
        "q": "Who started Amul?",
        "must": ["Polson"],
        "forbid": [],
    },
    {
        "q": "Compare Titan and HMT",
        "must": ["Watch Industry", "Titan"],
        "forbid": [],
    },
    {
        "q": "What happened to Satyam?",
        "must": ["Satyam"],
        "forbid": [],
    },
]

UNANSWERABLE = [
    "Why did South Korea's chaebols struggle in the 1997 Asian financial crisis?",
    "What was the business story behind Nintendo's Wii console?",
]

POOR_SUGGESTION_RE = re.compile(
    r"^What business lessons does\b|^What is the story behind\b|^What did .+ build in Indian business\?$",
    re.I,
)
NO_STORY_RE = re.compile(r"does not (?:yet )?have|doesn't (?:yet )?have|do not (?:yet )?have|don't (?:yet )?have|no story", re.I)


def ask(base_url, question, timeout=90):
    url = base_url.rstrip("/") + "/api/chat"
    body = json.dumps({"message": question, "history": []}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            status = resp.status
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}") from e
    return data, status, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="https://ask.thebizdom.in")
    args = ap.parse_args()

    failures = 0
    times = []
    for item in ANSWERABLE:
        q = item["q"]
        try:
            data, status, dt = ask(args.base_url, q)
            times.append(dt)
            sources = data.get("sources") or []
            titles = [s.get("title", "") for s in sources]
            sugg = data.get("suggestions") or []
            ok = status == 200 and len(sources) >= 1 and len(sources) <= 4
            for sub in item["must"]:
                if not any(sub.lower() in t.lower() for t in titles):
                    ok = False
            for sub in item["forbid"]:
                if any(sub.lower() in t.lower() for t in titles):
                    ok = False
            for s in sources:
                if len(s.get("excerpt", "")) > 170:
                    ok = False
            if any(POOR_SUGGESTION_RE.search(s) for s in sugg) or len(sugg) > 3:
                ok = False
            if "SOURCES_USED" in data.get("reply", ""):
                ok = False
        except Exception as e:  # noqa: BLE001
            ok = False
            dt = 0.0
            titles = []
            sugg = []
            data = {"error": str(e)}
        print(f"{'PASS' if ok else 'FAIL'} | {dt:.2f}s | {q}")
        print(f"      sources: {titles}")
        print(f"      suggestions: {sugg}")
        if not ok:
            failures += 1
            print(f"      detail: {str(data)[:400]}")

    for q in UNANSWERABLE:
        try:
            data, status, dt = ask(args.base_url, q)
            times.append(dt)
            sources = data.get("sources") or []
            reply = data.get("reply", "")
            ok = status == 200 and len(sources) == 0 and bool(NO_STORY_RE.search(reply))
        except Exception as e:  # noqa: BLE001
            ok = False
            dt = 0.0
            sources = []
            reply = str(e)
        print(f"{'PASS' if ok else 'FAIL'} | {dt:.2f}s | {q} [unanswerable]")
        print(f"      sources ({len(sources)}): {[s.get('title') for s in sources]}")
        print(f"      reply: {reply[:260]}")
        if not ok:
            failures += 1

    avg = sum(times) / len(times) if times else 0.0
    print(f"\nSummary: {10 - failures}/10 passed. Average response time {avg:.2f}s.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
