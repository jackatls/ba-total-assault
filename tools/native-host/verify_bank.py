"""Run unassisted full native battles. This checks spawning and passive dependencies, not EX coverage."""

import argparse
import collections
import json
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from collect_student import rd, save, sha
from roster import play, stage
from student_team import build
from verify_offline_rosters import ARCHIVE_SHA, NAME, heroes


def available(bank, ids):
    for h in ids:
        loose = bank / str(h)
        archive = bank / "compressed" / (str(h) + ".zip")
        if (loose / "effects/verified.json").exists():
            profile, effects = rd(loose / "receipt.json"), rd(loose / "effects/verified.json")
        elif archive.exists():
            with zipfile.ZipFile(archive) as z:
                profile = json.loads(z.read("receipt.json"))
                effects = json.loads(z.read("effects/verified.json"))
        else:
            continue
        yield h, profile["profile"]["SquadType"]["value"], len(effects["missing"])


def verify(checkout, bank, output, wait, requested, single=False):
    output.mkdir(exist_ok=True, parents=True)
    local = checkout / ".local"
    archive = local / "private-release" / (NAME + ".zip")
    if (
        not __debug__
        or sha(archive) != ARCHIVE_SHA
        or sha(bank / "profiles.db") != rd(bank / "profiles.json")["sha256"]
    ):
        raise ValueError("Invalid release or account snapshot")
    ids = set(requested or rd(bank / "all-potential/proof.json")["ids"])
    done = set()
    progress = output / "results.jsonl"
    if progress.exists():
        for line in progress.read_text("utf8").splitlines():
            previous = json.loads(line)
            if previous["ok"]:
                done.update(previous["changed"])
    until = time.monotonic() + wait
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="v-") as scratch:
        root = Path(scratch)
        with zipfile.ZipFile(archive) as z:
            rows = json.loads(z.read(NAME + "/catalog.json"))["scenarios"]
            (row,) = (e for e in rows if e["id"] == "raid-geburah-tm-52ex")
            stage(z, row, local, root)
        original = heroes(rd(root / "scenario/fixture.json"))
        while ids - done:
            remaining = ids - done
            slots = collections.defaultdict(list)
            for hero, role, gaps in available(bank, sorted(remaining)):
                slots[role].append(hero)
            swaps = {}
            for position in original:
                if single and swaps:
                    break
                options = slots[position["row"]]
                old = position["id"]
                if old in options:
                    swaps[old] = old
                    options.remove(old)
                elif options:
                    choice = next((h for h in options if h not in [r["id"] for r in original]), None)
                    if choice is not None:
                        swaps[old] = choice
                        options.remove(choice)
            if not swaps:
                if time.monotonic() >= until:
                    break
                time.sleep(8)
                continue
            if shutil.disk_usage(output).free < 155 * 2**20:
                raise OSError("Low disk space")
            key = "-".join(str(x) for x in swaps.values())
            case = output / key
            if case.exists():
                key += "-retry-" + str(time.time_ns())
                case = output / key
            case.mkdir(exist_ok=False)
            info = dict(changed=list(swaps.values()), swaps=swaps, case=key, ok=False)
            try:
                with tempfile.TemporaryDirectory(dir=root) as work:
                    team = Path(work) / "team"
                    proof = build(
                        local,
                        bank,
                        team,
                        swaps,
                        root,
                        bank / "all-potential",
                        True,
                        bank / "profiles.db",
                    )
                    save(case / "team.json", proof)
                    run = Path(work) / "run"
                    try:
                        play(row, root, team, None, run, 600)
                    finally:
                        for name in [
                            "stderr.log",
                            "numeric-logs.json",
                            "checkpoints.jsonl.gz",
                            "configuration.json",
                            "process.json",
                        ]:
                            if (run / name).is_file():
                                shutil.copyfile(run / name, case / name)
                    report = rd(run / "report.json")
                    members = [int(q["characterId"]) for q in rd(case / "numeric-logs.json")]
                    if members != proof["selected"]:
                        raise ValueError("Native line-up mismatch: " + str(members))
                    info.update(
                        ok=True,
                        players=members,
                        frames=report["updates"],
                        exe=report["original_exe_loaded"],
                        unity=report["unity_player_loaded"],
                        checkpoints=sha(case / "checkpoints.jsonl.gz"),
                    )
            except Exception as exc:
                info.update(error=type(exc).__name__, message=str(exc)[-430:])
            with progress.open("a", encoding="utf8") as f:
                f.write(json.dumps(info) + "\n")
            print(key, info["ok"], info.get("message", "")[-120:], flush=True)
            done.update(swaps.values())
    passed = (
        {
            h
            for record in map(json.loads, progress.read_bytes().splitlines())
            if record["ok"]
            for h in record["changed"]
        }
        if progress.exists()
        else set()
    )
    print("verified", len(ids & passed), "of", len(ids), "unverified", sorted(ids - passed))
    if ids - passed:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--wait", type=int, default=0)
    p.add_argument("--ids", type=int, nargs="+")
    p.add_argument("--single", action="store_true")
    a = p.parse_args()
    verify(a.checkout.resolve(), a.bank.resolve(), a.output.resolve(), a.wait, a.ids, a.single)
