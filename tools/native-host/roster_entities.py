"""Collect native object stats and secondary effects referenced by a bank's skill graphs."""

import argparse
import itertools
from pathlib import Path

import collect_student as cap
from additional_effects import definitions
from student_effects import pair


def links(rows):
    objects = set()
    effects = set()
    for row in rows:
        for n in row["nodes"]:
            entity = n["type"].split(",", 1)[0].endswith("ObstacleEntityDAO")
            for f in n.get("fields", []):
                value = (f["value"] or {}).get("value")
                if not isinstance(value, str) or not value:
                    continue
                if entity and f["name"] == "UniqueName":
                    objects.add(value)
                if f["name"] == "ExecuteAccumulateLogicEffectOnly":
                    effects.update(x.strip() for x in value.split(",") if x.strip())
    return objects, effects


def collect(checkout, source, output):
    cap.repo = checkout
    cert = cap.rd(source / "all-potential/proof.json")
    version = cap.rpc("info")["version"]
    if version != cert["version"]:
        raise ValueError("Archive and capture versions differ")
    objects = set()
    effects = set()
    for hero in cert["ids"]:
        extra = source / "additional" / f"{hero}.json"
        rows = cap.rd(extra)["rows"] if extra.is_file() else []
        o, e = links(itertools.chain(definitions(source, hero), rows))
        objects.update(o)
        effects.update(e)
    output.mkdir(parents=True, exist_ok=False)
    hashes = {}

    def write(name, data):
        cap.save(output / name, data)
        hashes[name] = cap.sha(output / name)

    for i, key in enumerate(sorted(objects)):
        row = cap.probe("exportRow", service="MX.Data.ObstacleData", field="statDic", hashKey=key)
        if (
            row["selection"]["service"] != "MX.Data.ObstacleData"
            or row["selection"]["field"] != "statDic"
        ):
            raise ValueError("Invalid obstacle stat selection")
        write(f"object-{i:03d}.json", row)
    for i, key in enumerate(sorted(effects)):
        result = cap.probe(
            "exportLogicEffects", requests=[{"group": key, "level": l} for l in range(1, 11)]
        )
        returned = [pair(r) for r in result["rows"]] + [
            (e["group"], e["level"]) for e in result["missingKeys"]
        ]
        if sorted(returned) != [(key, l) for l in range(1, 11)] or not result["rows"]:
            raise ValueError("Invalid secondary effect response")
        write(f"effect-{i:03d}.json", result)
    cap.save(
        output / "proof.json",
        dict(version=version, hashes=hashes, objects=sorted(objects), effects=sorted(effects)),
    )
    print(len(objects), "native object stats", len(effects), "effect groups")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    collect(a.checkout.resolve(), a.source.resolve(), a.output.resolve())
