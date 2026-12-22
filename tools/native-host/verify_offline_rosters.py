"""Read the published catalog, then cold-replay a real ten-hero scene and the six-hero EX plan."""

import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

NAME = "BA-Offline-Windows-x64-20261204"
ARCHIVE_SHA = "efd60dace04b2096d0ac7a109715a0ef1211821694a92fcf4559706b1d62efc8"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def save(p, v):
    with p.open("x", encoding="utf8") as f:
        json.dump(v, f, indent=2, ensure_ascii=False)


def heroes(graph):
    def number(node, name):
        (field,) = [f for f in node["fields"] if f["name"] == "<" + name + ">k__BackingField"]
        return int.from_bytes(bytes.fromhex(field["value"]["hex"]), "little")

    return [
        dict(
            id=number(n, "HeroId"),
            level=number(n, "Level"),
            grade=number(n, "Grade"),
            row=number(n, "EchelonSlotType"),
            slot=number(n, "EchelonSlotNumber"),
        )
        for n in graph["nodes"]
        if n["type"].split(",")[0] == "MX.Logic.Data.HeroSetting"
    ]


def catalog(z):
    prefix = NAME + "/"
    cat = json.loads(z.read(prefix + "catalog.json"))
    assert cat["format"] == "ba-offline-multimode-v1"
    rows = {}
    stats = Counter()
    rosters = Counter()
    for e in cat["scenarios"]:
        key = e["id"]
        f = e["files"]
        h = f["scenario/fixture.json"]
        assert key not in rows
        blob = z.read(prefix + "blobs/" + h)
        assert hashlib.sha256(blob).hexdigest() == h
        squad = heroes(json.loads(blob))
        assert len(squad) == (10 if e["mode"] == "multifloor" else 6)
        rosters[tuple(v["id"] for v in squad)] += 1
        stats[e["mode"]] += 1
        rows[key] = dict(
            mode=e["mode"],
            stage=e["stageId"],
            fixture=h,
            heroes=squad,
            assembly=f["runtime/GameAssembly.dll"],
        )
    assert len(rows) == 85
    return cat, dict(
        scenarios=rows,
        modes=dict(stats),
        rosters=[dict(ids=list(k), count=n) for k, n in rosters.items()],
    )


def extract(z, root, row):
    files = set(row["files"].values())
    for item in z.infolist():
        rel = item.filename.removeprefix(NAME + "/")
        if rel == item.filename or item.is_dir():
            continue
        if rel.startswith("blobs/") and rel[6:] not in files:
            continue
        path = root / rel
        assert path.resolve() == path and path.is_relative_to(root) and not path.exists()
        path.parent.mkdir(exist_ok=True, parents=True)
        with z.open(item) as src, path.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        if rel.startswith("blobs/"):
            assert sha(path) == rel[6:]
    assert len(list((root / "blobs").iterdir())) == len(files)


def sampled(v):
    fields = (
        "battle",
        "logicState",
        "entities",
        "summary",
        "cards",
        "skillUses",
        "buffs",
        "internals",
        "world",
    )
    x = v.get("state", v)
    return v.get("afterFrames", v.get("frame")), {k: x[k] for k in fields if k in x}


def comparable(x):
    if isinstance(x, dict):
        return {k: comparable(v) for k, v in x.items() if k != "SkillCardUniqueId"}
    if isinstance(x, list):
        return [comparable(q) for q in x]
    if isinstance(x, tuple):
        return tuple(map(comparable, x))
    return x


def verify(z, base, out, row):
    key = row["id"]
    target = out / key
    footprint = sum(z.getinfo(NAME + "/blobs/" + d).file_size for d in set(row["files"].values()))
    assert shutil.disk_usage(out).free > footprint + 140 * 2**20
    with tempfile.TemporaryDirectory(dir=out, prefix="scratch-") as temp:
        root = Path(temp).resolve()
        extract(z, root, row)
        print("run", key, row["reference_frames"], flush=True)
        with (out / (key + ".log")).open("xb") as log:
            subprocess.run(
                [
                    str(root / "python/python.exe"),
                    "-B",
                    str(root / "launch.py"),
                    "replay",
                    key,
                    "--output",
                    str(target),
                ],
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=160,
            )
    rep = read(target / "report.json")
    assert rep["completed"] and not rep["original_exe_loaded"] and not rep["unity_player_loaded"]
    assert rep["accepted_steps"] == (52 if key.endswith("52ex") else 0)
    assert rep["updates"] == row["reference_frames"]
    with gzip.open(target / "checkpoints.jsonl.gz", "rt", encoding="utf8") as stream:
        actual = [sampled(json.loads(t)) for t in stream]
    assert len(actual) == row["reference_pairs"]
    proof = dict(
        frames=rep["updates"],
        casts=rep["accepted_steps"],
        samples=len(actual),
        report=sha(target / "report.json"),
        checkpoints=sha(target / "checkpoints.jsonl.gz"),
        exe=False,
        unity=False,
    )
    if not key.endswith("52ex"):
        refs = read(
            base / "tools/native-host/evidence/20261204-highest-background-after-dependencies.json"
        )
        (ref,) = [
            i
            for i in refs[row["mode"]]["results"]
            if str(i["stageId"]) == str(row["stageId"]) and i["backgroundStatus"] == "observed_match"
        ]
        path = base / ref["evidenceDirectory"] / "checkpoints.jsonl"
        prev = [sampled(json.loads(t)) for t in path.read_text("utf8").splitlines()]
        assert len(prev) == len(actual)
        proof["reference"] = sha(path)
        proof["exact_with_ids"] = sum(x == y for x, y in zip(prev, actual, strict=True))
        proof["equal_without_card_instance_id"] = sum(
            comparable(x) == comparable(y) for x, y in zip(prev, actual, strict=True)
        )
        assert proof["equal_without_card_instance_id"] == len(prev)
    print(key, proof, flush=True)
    return proof


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("checkout", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--scenes", nargs="*", default=["multifloor-31124", "raid-geburah-tm-52ex"])
    args = ap.parse_args()
    base = args.checkout.resolve()
    out = args.output.resolve()
    archive = base / ".local/private-release" / (NAME + ".zip")
    assert __debug__ and sha(archive) == ARCHIVE_SHA
    out.mkdir(exist_ok=False, parents=True)
    with zipfile.ZipFile(archive) as z:
        cat, meta = catalog(z)
        meta.update(archive=ARCHIVE_SHA, script=sha(Path(__file__)))
        save(out / "scenes.json", meta)
        print(meta["modes"], meta["rosters"], flush=True)
        for item in args.scenes:
            (row,) = [r for r in cat["scenarios"] if r["id"] == item]
            proof = verify(z, base, out, row)
            save(out / (item + ".json"), proof)


if __name__ == "__main__":
    main()
