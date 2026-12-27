"""Rebuild rwide/data/schema.json from two MIT-licensed community catalogs.

usage: python tools/build_schema.py <rw-extension checkout> <rwmod-ini-completion checkout>
"""
import json
import re
import sys
from pathlib import Path


def family(section):
    head = section.split("_")[0]
    return "global_resource" if section.startswith("global_resource") else head


def main(ext, lang):
    ext, lang = Path(ext) / "extension", Path(lang)
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))
    ref = load(ext / "xlsx-catalog.json")
    by_section = load(ext / "section-catalog.json")
    game = load(lang / "data" / "rwmod-lang.json")

    sections = {k: set(v) for k, v in by_section.items() if not k.startswith("_")}
    sections.pop("action_spawnedInitialize", None)
    for name, keys in game["sectionKeys"].items():
        sections.setdefault(family(name), set()).update(keys)
    keys = {}
    for k, v in ref.items():
        keys[k] = {"type": v.get("type", ""), "doc": v.get("description", "")}
    schema = {
        "sections": {k: sorted(v) for k, v in sorted(sections.items())},
        "universal": by_section.get("_universal", []),
        "keys": keys,
        "sounds": game["sounds"],
        "effects": game["builtinEffects"],
        "units": game["units"],
        "sharedImages": game["sharedImages"],
    }
    out = Path(__file__).resolve().parent.parent / "rwide" / "data" / "schema.json"
    out.write_text(json.dumps(schema, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main(*sys.argv[1:3])
