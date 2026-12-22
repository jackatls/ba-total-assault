"""Resolve native battle effects by group and actual available skill levels.
No inference from student IDs, EX names or suffixes. Keep unsuccessful queries explicit.
"""

import argparse
import collections
from pathlib import Path

import collect_student as cap
from collect_student import probe, rd, rpc, save, sha


def field(n, k):
    return next(t["value"] for t in n["fields"] if t["name"] == k)


def number(v):
    return int.from_bytes(bytes.fromhex(v["hex"]), "little", signed=True)


def pair(row):
    k = row["selection"]["key"]
    n = k["nodes"][k["root"]["$ref"]]
    return field(n, "Item1")["value"], number(field(n, "Item2"))


def groups(row):
    nodes = row["nodes"]
    out = set()
    for n in nodes:
        for f in n.get("fields", []):
            if f["name"] != "LogicEffectGroupIds" or not f["value"]:
                continue
            v = nodes[f["value"]["$ref"]]
            if v["kind"] == "array":
                items = v["items"]
            else:
                size = number(field(v, "_size"))
                items = nodes[field(v, "_items")["$ref"]]["items"][:size] if size else []
            for s in items:
                if s is not None and s.get("value"):
                    out.add(s["value"])
    return out


def material(p):
    receipt = rd(p / "receipt.json")
    assert all(sha(p / k) == d for k, d in receipt["digests"].items())
    levels = collections.defaultdict(set)
    for f in p.glob("skills-*.json"):
        for r in rd(f)["rows"]:
            name, l = pair(r)
            levels[name].add(l)
    need = set()
    dep = {}
    for g in receipt["groups"]:
        data = rd(p / ("dao-" + g + ".json"))
        if not data["rows"]:
            if levels[g]:
                raise RuntimeError("Missing DAO for " + g)
            continue
        (row,) = data["rows"]
        ids = groups(row)
        if not levels[g]:
            raise RuntimeError("Missing skill levels for " + g)
        dep[g] = sorted(ids)
        need.update((e, l) for e in ids for l in levels[g])
    return sorted(need), dep


def collect(p):
    p = p.resolve()
    need, dep = material(p)
    info = rpc("info")
    assert info["version"] == rd(p / "source.json")["version"]
    dest = p / "effects"
    dest.mkdir(exist_ok=True)
    results = []
    missing = []
    pages = {}
    for i in range(0, len(need), 10):
        part = need[i : i + 10]
        q = dest / f"part-{i:04d}.json"
        if not q.exists():
            v = probe("exportLogicEffects", requests=[dict(group=g, level=l) for g, l in part])
            save(q, v)
        v = rd(q)
        pages[q.name] = sha(q)
        got = [pair(r) for r in v["rows"]]
        bad = [(e["group"], e["level"]) for e in v["missingKeys"]]
        assert sorted(got + bad) == part
        results.extend(got)
        missing.extend(bad)
    assert sorted(results + missing) == need
    proof = dict(
        version=info["version"],
        bridge=info["sourceSha256"],
        source=sha(p / "receipt.json"),
        tool=sha(Path(__file__)),
        files=pages,
        dependencies=dep,
        requested=len(need),
        exported=len(results),
        missing=[list(x) for x in missing],
    )
    save(dest / "verified.json", proof)
    print(
        p.name,
        "groups",
        len({g for g, l in need}),
        "queries",
        len(need),
        "read",
        len(results),
        "missing",
        len(missing),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("bank", type=Path)
    parser.add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    cap.repo = args.checkout.resolve()
    for s in args.ids:
        collect(args.bank / str(s))


if __name__ == "__main__":
    main()
