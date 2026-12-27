"""CLI for placing persistent events on the map."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from embedding_service.locations.locator import locate_events
from embedding_service.locations.place_index import PlaceIndex
from embedding_service.logging_utils import setup_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Add GeoNames locations to an event feed")
    parser.add_argument("--events-json", type=Path, default=Path("outputs/events-pending.json"))
    parser.add_argument("--countries", type=Path, default=Path("../resources/world.json"))
    parser.add_argument("--geonames", type=Path, default=Path("../data/geonames-cities500.zip"))
    parser.add_argument("--cache-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--log-level", default="INFO")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    setup_logging(args.log_level)
    started = time.perf_counter()
    feed = json.loads(args.events_json.read_text(encoding="utf-8"))
    index = PlaceIndex.load(args.countries, args.geonames, args.cache_dir)
    try:
        placed = locate_events(feed["events"], index)
    finally:
        index.close()
    temporary = args.events_json.with_suffix(".tmp")
    temporary.write_text(json.dumps(feed, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, args.events_json)
    print(json.dumps({"events": len(feed["events"]), "placed": placed,
                      "seconds": round(time.perf_counter() - started, 1)}))


if __name__ == "__main__":
    main()
