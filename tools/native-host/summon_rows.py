"""Read referenced summon definitions from the same native data service."""

import argparse
import json
import zipfile
from pathlib import Path

import collect_student as cap
import student_effects


def summon_names(obj):
    return {
        field["value"]["value"]
        for r in obj["rows"]
        for n in r["nodes"]
        if n["type"].split(",")[0].endswith("CharacterEntityDAO")
        for field in n.get("fields", [])
        if field["name"] == "UniqueName" and field["value"]
    }


def references(bank):
    for f in bank.glob("*/dao-*.json"):
        yield from summon_names(cap.rd(f))
    for file in (bank / "compressed").glob("*.zip"):
        with zipfile.ZipFile(file) as z:
            for key in z.namelist():
                if key.startswith("dao-"):
                    blob = z.read(key)
                    if b"CharacterEntityDAO," in blob:
                        yield from summon_names(json.loads(blob))


def capture(checkout, bank):
    cap.repo = checkout
    for name in sorted(set(references(bank))):
        result = cap.probe(
            "rows",
            service=cap.C,
            field="characterDic",
            match=dict(property="DevName", contains=name),
            properties=["Id", "DevName"],
        )
        match = [int(q["key"]) for q in result["rows"] if q["values"]["DevName"] == name]
        if not match:
            match = [
                int(q["key"]) for q in result["rows"] if q["values"]["DevName"] == name + "_default"
            ]
        if len(match) != 1:
            print("unresolved", name, match, flush=True)
            continue
        (hero,) = match
        target = bank / "summons" / str(hero)
        if (target / "effects/verified.json").is_file():
            continue
        cap.collect(target.parent, hero, [], npc=True)
        student_effects.collect(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    a = p.parse_args()
    capture(a.checkout.resolve(), a.bank.resolve())
