"""One native EX per independent battle. Supply initial cards through TeamSetting before Init."""

import argparse
import concurrent.futures
import copy
import gzip
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from roster import HOST, opening, play, stage, students
from student_team import build, rd, save, sha
from verify_offline_rosters import ARCHIVE_SHA, NAME, heroes


def run(package, out, requested, frame, scene, workers):
    local = package / ".local"
    bank = package / "bank"
    archive = local / "private-release" / (NAME + ".zip")
    if (
        not __debug__
        or sha(archive) != ARCHIVE_SHA
        or sha(bank / "profiles.db") != rd(bank / "profiles.json")["sha256"]
    ):
        raise ValueError("Wrong archive or profile")
    pool = {h: row for h, row, _, _ in students(bank)}
    wanted = sorted(set(requested or pool))
    if not set(wanted) <= set(pool):
        raise ValueError("Student not in bank")
    template = rd(HOST / "examples/roster-mika-attack.json")
    out.mkdir(exist_ok=False, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix="ex-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(archive) as z:
            (row,) = (
                r for r in json.loads(z.read(NAME + "/catalog.json"))["scenarios"] if r["id"] == scene
            )
            stage(z, row, local, root)
        original = heroes(rd(root / "scenario/fixture.json"))

        def verify(hero):
            plan = copy.deepcopy(template)
            case = out / str(hero)
            case.mkdir()
            old = next((s["id"] for s in original if s["id"] == hero), None)
            if not old:
                old = next(s["id"] for s in original if s["row"] == pool[hero] and s["slot"] == 2)
            info = dict(id=hero, replace=old, scene=scene, seed=row["seed"], at=frame, ok=False)
            with tempfile.TemporaryDirectory(dir=root) as scratch:
                path = Path(scratch)
                dest = path / "team"
                run = path / "run"
                try:
                    proof = build(
                        local,
                        bank,
                        dest,
                        {old: hero},
                        root,
                        bank / "all-potential",
                        True,
                        bank / "profiles.db",
                    )
                    graph = rd(dest / "fixture.json")
                    opening(graph, [hero])
                    (dest / "fixture.json").write_text(
                        json.dumps(graph, separators=(",", ":"), ensure_ascii=False), "utf8"
                    )
                    step = plan["steps"][0]
                    step["card"]["characterId"] = str(hero)
                    step.update(atFrame=frame, latestFrame=frame + 60, skillIndex=0)
                    save(case / "plan.json", plan)
                    info.update(fixture=sha(dest / "fixture.json"), plan=sha(case / "plan.json"))
                    play(row, root, dest, case / "plan.json", run, frame)
                    report = rd(run / "report.json")
                    (cast,) = report["casts"]
                    if [int(x["characterId"]) for x in rd(run / "numeric-logs.json")] != proof[
                        "selected"
                    ] or int(cast["actual"]["characterId"]) != hero:
                        raise ValueError("Unexpected team or caster")
                    info.update(ok=True, cast=cast["actual"], updates=report["updates"])
                except Exception as exc:
                    info.update(error=type(exc).__name__, message=str(exc)[-480:])
                for name in ["numeric-logs.json", "inputs.jsonl", "stderr.log", "process.json"]:
                    if (run / name).is_file():
                        shutil.copyfile(run / name, case / name)
                checks = run / "checkpoints.jsonl.gz"
                if checks.exists():
                    try:
                        with gzip.open(checks) as stream:
                            for line in stream:
                                snap = json.loads(line)
                                if snap["battle"]["CurrentFrame"] == frame:
                                    info["hand"] = [
                                        int(h["card"]["CharacterId"]) if h["card"] else None
                                        for h in snap["cards"]["hand"]
                                    ]
                                    break
                    except (EOFError, OSError):
                        info["partial"] = True
            print(hero, info["ok"], info.get("hand"), info.get("message", "")[-98:], flush=True)
            return info

        with (
            concurrent.futures.ThreadPoolExecutor(workers) as executor,
            (out / "results.jsonl").open("x", encoding="utf8") as f,
        ):
            for result in executor.map(verify, wanted):
                f.write(json.dumps(result) + "\n")
                f.flush()
    return all(r["ok"] for r in map(json.loads, (out / "results.jsonl").read_bytes().splitlines()))


def matrix(package, output, manifest, workers):
    cases = rd(manifest)
    ids = [hero for c in cases for hero in c["ids"]]
    if sorted(ids) != sorted(rd(package / "bank/all-potential/proof.json")["ids"]):
        raise ValueError("Test plan must cover each bank member exactly once")
    inventory = rd(package / "sha256.json")
    for name, digest in inventory.items():
        if not (package / name).resolve().is_relative_to(package) or sha(package / name) != digest:
            raise ValueError("Installed package has changed")
        if name.startswith("host/") and sha(HOST / Path(name).name) != digest:
            raise ValueError("Testing host does not match installed host")
    output.mkdir(exist_ok=False, parents=True)
    save(
        output / "inventory.json",
        dict(package=sha(package / "sha256.json"), matrix=sha(manifest), runner=sha(Path(__file__))),
    )
    results = []
    for i, c in enumerate(cases):
        folder = output / f"set-{i}"
        run(package, folder, c["ids"], c["frame"], c["scene"], workers)
        for r in map(json.loads, (folder / "results.jsonl").read_bytes().splitlines()):
            if r["ok"] and (
                r["id"] not in r.get("hand", []) or int(r["cast"]["characterId"]) != r["id"]
            ):
                raise ValueError("Unverified card owner")
            results.append(r)
        print("Cumulative", sum(r["ok"] for r in results), "of", len(results), flush=True)
    if sorted(r["id"] for r in results) != sorted(ids) or not all(r["ok"] for r in results):
        return False
    records = [
        {k: r[k] for k in ("id", "scene", "seed", "at", "replace", "hand", "cast", "updates", "plan")}
        for r in results
    ]
    save(
        output / "ex-coverage.json",
        dict(
            archive=ARCHIVE_SHA,
            matrix=sha(manifest),
            runner=sha(Path(__file__)),
            students=len(records),
            updates=sum(r["updates"] for r in records),
            records=records,
        ),
    )
    return True


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--ids", type=int, nargs="+")
    p.add_argument("--frame", type=int, default=600)
    p.add_argument("--scene", default="raid-geburah-tm-52ex")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--matrix", type=Path)
    a = p.parse_args()
    if a.matrix and a.ids:
        p.error("Choose --matrix or --ids")
    passed = (
        matrix(a.package.resolve(), a.output.resolve(), a.matrix, a.workers)
        if a.matrix
        else run(a.package.resolve(), a.output.resolve(), a.ids, a.frame, a.scene, a.workers)
    )
    raise SystemExit(0 if passed else 1)
