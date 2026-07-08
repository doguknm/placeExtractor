"""CLI: python -m place_extractor <export.zip|dir|html> [--out result.json] [--city Istanbul]"""

import argparse
import json
from pathlib import Path

from .pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(prog="place_extractor")
    parser.add_argument("export", help="Instagram data export: directory, .zip, or .html")
    parser.add_argument("--out", default="extraction_result.json", help="output JSON path")
    parser.add_argument("--city", default=None, help="default city for place resolution")
    parser.add_argument("--seen-links", default=None, help="JSON file containing seen shared URLs")
    args = parser.parse_args()

    seen_links = _read_json_set(args.seen_links) if args.seen_links else None

    result = run(
        Path(args.export),
        city_hint=args.city,
        seen_links=seen_links,
    )
    Path(args.out).write_text(result.model_dump_json(indent=2), encoding="utf-8")
    if args.seen_links:
        Path(args.seen_links).write_text(
            json.dumps(sorted(seen_links or set()), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(
        f"{len(result.places)} places ({result.stats.places_resolved} resolved) "
        f"from {result.stats.messages_parsed} messages -> {args.out}"
        + (f" | {len(result.errors)} non-fatal errors" if result.errors else "")
    )


def _read_json_set(path: str) -> set[str]:
    state_path = Path(path)
    if not state_path.exists():
        return set()
    data = json.loads(state_path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {str(item) for item in data}
    if isinstance(data, dict):
        return {str(item) for item in data.get("items", [])}
    raise ValueError(f"{path} must contain a JSON list or an object with an items list")


if __name__ == "__main__":
    main()
