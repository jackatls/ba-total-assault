"""Resolve nested effect references and alternate levels for skills triggered by other skills."""

import argparse
import collections
import json
import zipfile
from pathlib import Path

import collect_student as cap
from student_effects import groups, pair


def inspect(rows):
    seen = collections.defaultdict(set)
    targets = set()
    for r in rows:
        if r["selection"].get("kind") == "lru":
            g, l = pair(r)
            seen[g].add(l)
        targets.update(groups(r))
        for n in r["nodes"]:
            for f in n.get("fields", []):
                if "LogicEffectGroupId" in f["name"]:
                    v = (f["value"] or {}).get("value")
                    if v and isinstance(v, str):
                        targets.update(x.strip() for x in v.split(",") if x.strip())
    return seen, targets


def definitions(bank, h):
    zfile = bank / "compressed" / (str(h) + ".zip")
    if zfile.exists():
        with zipfile.ZipFile(zfile) as z:
            for name in z.namelist():
                if name.startswith(("effects/part-", "dao-")):
                    yield from json.loads(z.read(name))["rows"]
    else:
        folder = bank / str(h)
        for file in [*folder.glob("dao-*.json"), *folder.glob("effects/part-*.json")]:
            yield from cap.rd(file)["rows"]


def run(checkout, bank, ids, overrides):
    cap.repo = checkout
    version = cap.rpc("info")["version"]
    if version != cap.rd(bank / "all-potential/proof.json")["version"]:
        raise ValueError("Client changed")
    dest = bank / "additional"
    dest.mkdir(exist_ok=True)
    selected = ids or cap.rd(bank / "all-potential/proof.json")["ids"]
    for h in selected:
        target = dest / (str(h) + ".json")
        if target.exists():
            continue
        found, links = inspect(definitions(bank, h))
        wanted = links - set(found)
        if overrides:
            wanted.update(g for g, levels in found.items() if len(levels) < 10)
        seen = {(g, l) for g in found for l in found[g]}
        rows = []
        while wanted:
            queries = sorted({(g, l) for g in wanted for l in range(1, 11)} - seen)
            seen.update(queries)
            more = []
            for i in range(0, len(queries), 10):
                part = queries[i : i + 10]
                resp = cap.probe(
                    "exportLogicEffects", requests=[dict(group=g, level=l) for g, l in part]
                )
                if (
                    sorted(
                        [pair(r) for r in resp["rows"]]
                        + [(r["group"], r["level"]) for r in resp["missingKeys"]]
                    )
                    != part
                ):
                    raise ValueError("Incomplete response")
                more.extend(resp["rows"])
            rows.extend(more)
            _, wanted = inspect(more)
        cap.save(
            target,
            dict(
                format="ba-managed-data-field-v1",
                rows=rows,
                version=version,
                sensitiveLocalOnly=True,
                fullLevelProbe=overrides,
            ),
        )
        cap.save(dest / (str(h) + ".proof.json"), dict(hash=cap.sha(target), version=version, hero=h))
        print(h, "extra", len(rows), len(seen), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    p.add_argument("--levels", action="store_true")
    p.add_argument("--ids", type=int, nargs="+")
    args = p.parse_args()
    run(args.checkout.resolve(), args.bank.resolve(), args.ids, args.levels)
