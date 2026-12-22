"""Audit native runs and publish only a compact, non-account roster coverage report."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from collect_student import rd, sha
from roster import students
from verify_offline_rosters import ARCHIVE_SHA


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def checkpoint_summary(path):
    digest = hashlib.sha256()
    count = 0
    with gzip.open(path, "rb") as f:
        for line in f:
            item = json.loads(line)
            digest.update(json.dumps(item, sort_keys=True, separators=(",", ":")).encode("utf8") + b"\n")
            count += 1
    require(count > 1, "Missing state samples")
    return dict(count=count, sha256=digest.hexdigest())


def collect(package, folders, tests, reference):
    bank = package / "bank"
    inventory = rd(package / "sha256.json")
    for name, expected in inventory.items():
        path = (package / name).resolve()
        require(path.is_relative_to(package.resolve()) and sha(path) == expected, name)
    ids = {s[0] for s in students(bank)}
    proof = rd(bank / "all-potential/proof.json")
    require(ids == set(proof["ids"]), "Roster mismatch")
    seen = set()
    battles = []
    for directory in folders:
        for line in (directory / "results.jsonl").read_bytes().splitlines():
            r = json.loads(line)
            require(r["ok"] and not r["exe"] and not r["unity"] and r["frames"] > 0, r["case"])
            case = directory / r["case"]
            team = rd(case / "team.json")
            require(team["build"] == inventory["host/student_team.py"], "Builder differs")
            require(
                [int(x["characterId"]) for x in rd(case / "numeric-logs.json")]
                == team["selected"]
                == r["players"],
                r["case"],
            )
            selected = [r["swaps"].get(str(h), h) for h in team["initial"]]
            require(
                selected == r["players"] and sorted(r["swaps"].values()) == sorted(r["changed"]),
                r["case"],
            )
            require(sha(case / "checkpoints.jsonl.gz") == r["checkpoints"], r["case"])
            seen.update(r["changed"])
            battles.append(
                dict(
                    students=r["players"],
                    frames=r["frames"],
                    checkpoints=checkpoint_summary(case / "checkpoints.jsonl.gz"),
                )
            )
    require(seen == ids, "Incomplete or unexpected coverage")
    cases = {}
    for name in ("binah", "second", "cancel", "elim", "multi", "orig", "absent", "gear", "opening"):
        folder = tests / name
        team = rd(folder / "team.json")
        scenario = rd(folder / "scenario.json")
        require(
            scenario["archive"] == ARCHIVE_SHA and team["build"] == inventory["host/student_team.py"],
            name,
        )
        run = folder / "run-01"
        report = rd(run / "report.json")
        logs = rd(run / "numeric-logs.json")
        members = [int(x["characterId"]) for x in logs]
        require(
            members == team["selected"]
            and report["completed"]
            and not report["original_exe_loaded"]
            and not report["unity_player_loaded"],
            name,
        )
        require(report["accepted_steps"] == report["planned_steps"] == len(report["casts"]), name)
        if scenario["plan"]:
            require(sha(folder / "plan.json") == scenario["plan"], name)
        result = dict(
            scene=scenario["scene"],
            seed=scenario["seed"],
            students=members,
            frames=report["updates"],
            accepted=report["accepted_steps"],
            checkpoints=checkpoint_summary(run / "checkpoints.jsonl.gz"),
        )
        if name == "orig":
            require(
                result["frames"] == 7200
                and result["accepted"] == 52
                and result["checkpoints"] == checkpoint_summary(reference),
                name,
            )
            result["release_checkpoints_equal"] = True
        if name == "multi":
            require(len(members) == 10 and 10122 in members, name)
        if name == "gear":
            require(len([p for p in team["panels"] if p["gear"]]) == 2, name)
        if name == "opening":
            with gzip.open(run / "checkpoints.jsonl.gz") as source:
                state = next(
                    json.loads(line)
                    for line in source
                    if json.loads(line)["battle"]["CurrentFrame"] == 60
                )
            hand = [int(entry["card"]["CharacterId"]) for entry in state["cards"]["hand"]]
            require(
                hand == scenario["opening"] == [10122, 20008, 16016] and result["accepted"] == 1, name
            )
            result["hand_at_frame_60"] = hand
        if name in ("binah", "second", "cancel", "elim"):
            costs = [c["actual"]["cost"] for c in report["casts"]]
            require(costs == {"binah": [3], "second": [1, 4], "cancel": [1, 0], "elim": [3]}[name], name)
            require(all(int(c["actual"]["characterId"]) == 10122 for c in report["casts"]), name)
            damage = sum(
                int(x["AppliedSum"])
                for m in logs
                if int(m["characterId"]) == 10122
                for x in m["given"]
                if x["Source"]["label"] == "Ex" and x["Category"]["label"] == "Damage"
            )
            require(damage == 0 if name == "cancel" else damage > 0, name)
            result.update(mika_ex_applied=damage, casts=[c["actual"] for c in report["casts"]])
        if name == "binah":
            other = folder / "run-02"
            repeat = rd(other / "report.json")
            require(
                repeat["completed"]
                and not repeat["original_exe_loaded"]
                and not repeat["unity_player_loaded"]
                and report["casts"] == repeat["casts"]
                and rd(other / "numeric-logs.json") == logs
                and result["checkpoints"] == checkpoint_summary(other / "checkpoints.jsonl.gz"),
                name,
            )
            result["repeat_equal"] = True
        cases[name] = result
    return dict(
        archive_sha256=ARCHIVE_SHA,
        bank_version=proof["version"],
        scope="Unassisted Geburah TM roster coverage plus selected native EX and control tests. No claim of client equivalence for substituted teams.",
        students=len(seen),
        battles=len(battles),
        updates=sum(x["frames"] for x in battles),
        cases=cases,
        coverage=sorted(battles, key=lambda x: x["students"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("tests", type=Path)
    p.add_argument("reference", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("folders", nargs="+", type=Path)
    args = p.parse_args()
    result = collect(args.package, args.folders, args.tests, args.reference)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
    print(
        result["students"], "students", result["battles"], "native battles", result["updates"], "updates"
    )
