#!/usr/bin/env python3
"""Read every official page Regulatory Radar is registered to read, twice.

The tests use stand-in pages. This runs the product's own fetcher against the
real ones, so a page that moved, blocks the reader or returns no text is seen
before a release rather than by a caller. The second read shows pages whose
visible text differs a moment later: those would be reported as changed when
nothing in the rule changed.

It prints one line per page and exits 1 when a page cannot be read.

  python3 scripts/radar_source_probe.py [--jurisdiction jp] [--pause 5]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "regulatory-radar-agent"))

from src.live_sources import (  # noqa: E402
    OFFICIAL_SOURCES, _diff_excerpt, collect_source_evidence)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jurisdiction")
    parser.add_argument("--pause", type=float, default=5.0)
    args = parser.parse_args(argv)
    sources = [s for s in OFFICIAL_SOURCES
               if args.jurisdiction in (None, s.jurisdiction)]
    if not sources:
        print(f"no registered page for {args.jurisdiction}")
        return 1
    started = time.monotonic()
    _, first, errors = collect_source_evidence(sources, {})
    took = time.monotonic() - started
    time.sleep(args.pause)
    _, second, again = collect_source_evidence(sources, {})
    later = {snap["source_id"]: snap for snap in second}
    failed = {e["source_id"]: e["message"] for e in errors + again}
    read = {snap["source_id"]: snap for snap in first}
    moved = 0
    for source in sources:
        name = f"{source.jurisdiction:10} {source.source_id:38}"
        if source.source_id in failed:
            print(f"FAIL     {name} {failed[source.source_id]}")
            continue
        snap = read[source.source_id]
        steady = snap["sha256"] == later[source.source_id]["sha256"]
        moved += not steady
        print(f"{'ok' if steady else 'UNSTEADY':8} {name} "
              f"{len(snap['normalized_text']):7} characters  "
              f"{' '.join(snap['normalized_text'].split())[:90]}")
        if not steady:
            for line in _diff_excerpt(snap["normalized_text"],
                                      later[source.source_id]["normalized_text"]):
                print(f"           {line}")
    print(f"{len(sources) - len(failed)} of {len(sources)} pages read, "
          f"{moved} differed on a second read, one full pass took {took:.1f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
