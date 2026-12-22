"""Offline team builder and runner for the 85-scene Windows release."""

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from collect_student import rd, save, sha
from student_team import build, edit, fields, node, num
from student_team import team as members_in
from verify_offline_rosters import ARCHIVE_SHA, NAME

HOST = Path(__file__).resolve().parent
BUNDLED_BANK = HOST / "data" / "BA-Team-270-bank.zip"
BANK_SHA = "87300dec2d4c55e707ff77f11859dec8636093383a9be30f608ff0e6fa018ced"


def install_bank(source, dest):
    """Extract the pin-checked snapshot on the destination volume, with no in-place merge."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Choose an unused directory for the bank: {dest}")
    if not source.is_file() or sha(source) != BANK_SHA:
        raise ValueError(f"Missing or mismatched roster data: {source} (expected SHA-256 {BANK_SHA})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="roster-", dir=dest.parent) as tmp:
        staging = Path(tmp) / "bank"
        with zipfile.ZipFile(source) as archive:
            for entry in archive.infolist():
                parts = entry.filename.split("/")
                if (len(parts) < 2 or parts[0] != "bank" or
                        any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts)):
                    raise ValueError(f"Invalid roster path: {entry.filename}")
                target = staging.joinpath(*parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as data, target.open("xb") as f:
                    shutil.copyfileobj(data, f)
        if sha(staging / "profiles.db") != rd(staging / "profiles.json")["sha256"]:
            raise ValueError("Mismatched roster profiles")
        heroes = sorted(hero for hero, *_ in students(staging))
        if len(heroes) != 270 or heroes != sorted(rd(staging / "all-potential/proof.json")["ids"]):
            raise ValueError("Incomplete roster snapshot")
        staging.rename(dest)
    print(f"Installed {len(heroes)} students in {dest}", file=sys.stderr)


def resolve_bank(checkout, explicit=None):
    if explicit is not None:
        bank = explicit.resolve()
        if not bank.is_dir():
            raise FileNotFoundError(f"Missing --bank directory: {bank}")
        return bank
    original = checkout / ".local/team-expansion-01/captured"
    if original.is_dir():
        return original
    portable = checkout / "bank"
    if portable.is_dir():
        return portable
    install_bank(BUNDLED_BANK, original)
    return original


def opening(graph, selected):
    members = {num(fields(h)["HeroId"]): fields(h)["HeroId"] for h in members_in(graph)}
    if (
        not 1 <= len(selected) <= 3
        or len(selected) != len(set(selected))
        or not set(selected) <= set(members)
    ):
        raise ValueError("Invalid preferred initial cards")
    (prefs,) = [
        fields(n)["SkillCardMulliganCharacterIds"]
        for n in graph["nodes"]
        if n["type"].split(",")[0] == "MX.Logic.Data.TeamSetting"
        and fields(n)["SkillCardMulliganCharacterIds"] is not None
    ]
    lst = node(graph, prefs)
    array = copy.deepcopy(node(graph, fields(lst)["_items"]))
    if not array["type"].startswith("System.Int64[],"):
        raise ValueError("Unexpected initial hand array")
    # An empty array can be shared by other lists. Replace only this list's storage.
    array["id"] = len(graph["nodes"])
    array["items"] = [copy.deepcopy(members[h]) for h in selected]
    graph["nodes"].append(array)
    fields(lst)["_items"]["$ref"] = array["id"]
    edit(lst, _size=len(selected), _version=len(selected))


def students(bank):
    names = rd(bank / "names.json") if (bank / "names.json").is_file() else {}
    ids = {int(p.parent.name) for p in bank.glob("*/receipt.json") if p.parent.name.isdecimal()}
    ids.update(int(p.stem) for p in (bank / "compressed").glob("*.zip") if p.stem.isdecimal())
    for hero in sorted(ids):
        loose = bank / str(hero)
        if (loose / "receipt.json").is_file():
            receipt = rd(loose / "receipt.json")
            effects = rd(loose / "effects/verified.json")
        else:
            with zipfile.ZipFile(bank / "compressed" / f"{hero}.zip") as z:
                receipt = json.loads(z.read("receipt.json"))
                effects = json.loads(z.read("effects/verified.json"))
        if receipt["clock"]["hero"] != hero:
            raise ValueError(f"Wrong receipt for {hero}")
        profile = receipt["profile"]
        yield (
            hero,
            profile["SquadType"]["value"],
            names.get(str(hero), profile["DevName"]),
            len(effects["missing"]),
        )


def stage(z, row, local, temp):
    # The paths are only a read cache. Never trust a newer local file over the release hash.
    index = local / "private-release/verified-inputs.json"
    paths = rd(index) if index.is_file() else {}
    files = []
    for name, digest in row["files"].items():
        target = temp / name
        if not target.resolve().is_relative_to(temp):
            raise ValueError("Unsafe catalog path")
        target.parent.mkdir(exist_ok=True, parents=True)
        src = Path(paths.get(digest, ""))
        if src.is_file() and sha(src) == digest:
            try:
                if name.startswith("runtime/"):
                    # Windows can keep mapped DLLs and metadata locked across all
                    # hard links while another worker still has the runtime loaded.
                    raise OSError("Private copy required")
                os.link(src, target)
            except OSError:
                shutil.copyfile(src, target)
        else:
            with z.open(NAME + "/blobs/" + digest) as f, target.open("xb") as out:
                shutil.copyfileobj(f, out)
            if sha(target) != digest:
                raise ValueError("Invalid blob " + name)
        files.append(dict(path=name, sha256=digest))
    save(temp / "pack.json", dict(format="ba-native-scenario-pack-v5", files=files))


def play(row, root, team, plan, dest, stride=None):
    cfg = row["runtime_settings"]
    command = [
        sys.executable,
        "-B",
        str(HOST / "run-battle.py"),
        "--game",
        str(root / "runtime"),
        "--fixture",
        str(team / "fixture.json"),
        "--data-dir",
        str(team / "data"),
        "--output",
        str(dest),
        "--engine",
        "native-batch",
        "--timeout-seconds",
        "240",
        "--numeric-logs",
        "--checkpoint-frames",
        str(stride or cfg["checkpoint_frames"]),
        "--compress-checkpoints",
    ]
    for flag in ("release_observation_roots", "release_battle_roots", "ground_visual_directions"):
        if cfg.get(flag):
            command.append("--" + flag.replace("_", "-"))
    if cfg.get("api_cache") is False:
        command.append("--no-api-cache")
    if cfg.get("max_updates"):
        command += ["--max-updates", str(cfg["max_updates"])]
    for flag in ("stats", "buffs", "internals", "queues", "support", "world"):
        if cfg["observations"].get(flag):
            command.append("--" + flag)
    if plan:
        command += ["--plan", str(plan)]
    proc = subprocess.run(command, cwd=HOST)
    if proc.returncode:
        log = dest / "stderr.log"
        details = log.read_text("utf8", errors="replace")[-1200:] if log.exists() else ""
        raise RuntimeError(details or "Runner failed " + str(rd(dest / "process.json")))
    report = rd(dest / "report.json")
    if (
        not report["completed"]
        or report["original_exe_loaded"]
        or report["unity_player_loaded"]
        or report["accepted_steps"] != report["planned_steps"]
    ):
        raise RuntimeError("Incomplete or non-standalone battle")
    print(
        row["id"], report["updates"], "frames", report["accepted_steps"], "accepted EX", dest, flush=True
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("--bank", type=Path)
    p.add_argument("--scene", default="raid-geburah-tm-52ex")
    p.add_argument("--list", action="store_true")
    p.add_argument("--output", type=Path)
    p.add_argument("--replace", action="append", nargs=2, type=int, default=[], metavar=("OLD", "NEW"))
    p.add_argument("--plan", type=Path)
    p.add_argument(
        "--opening",
        type=int,
        nargs="+",
        metavar="ID",
        help="Native preferred opening cards (one to three distinct team members)",
    )
    p.add_argument("--checkpoint", type=int)
    p.add_argument("--repeat", type=int, default=1)
    args = p.parse_args()
    if not __debug__ or args.repeat < 1 or (args.checkpoint is not None and args.checkpoint < 1):
        p.error("Use normal Python and positive repeat/stride values")
    local = args.checkout.resolve() / ".local"
    bank = resolve_bank(args.checkout.resolve(), args.bank)
    archive = local / "private-release" / (NAME + ".zip")
    if not archive.is_file():
        if args.list:
            for hero, row, name, gaps in students(bank):
                print(hero, "Main" if row == 1 else "Support", name, "absent keys", gaps)
            print(f"Listed bank only. Scene and battle runtime missing: {archive}", file=sys.stderr)
            return
        p.error(f"Student data found at {bank}. Supply the offline runtime: {archive} (SHA-256 {ARCHIVE_SHA})")
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("Wrong release ZIP")
    with zipfile.ZipFile(archive) as z:
        entries = json.loads(z.read(NAME + "/catalog.json"))["scenarios"]
        if args.list:
            for row in entries:
                print(row["id"], row["group"], row["mode"], row["stageId"])
            for hero, row, name, gaps in students(bank):
                print(hero, "Main" if row == 1 else "Support", name, "absent keys", gaps)
            return
        matches = [r for r in entries if r["id"] == args.scene]
        if len(matches) != 1 or not args.output:
            p.error("Choose --scene from --list and supply an unused --output directory")
        row = matches[0]
        swaps = dict(args.replace)
        if not swaps or len(swaps) != len(args.replace):
            p.error("Specify --replace OLD NEW once per changed position")
        dest = args.output.resolve()
        dest.mkdir(exist_ok=False, parents=True)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix="ba-") as work:
            root = Path(work).resolve()
            stage(z, row, local, root)
            team = root / "team"
            cache = bank / "all-potential"
            profiles = bank / "profiles.db"
            if profiles.exists() and sha(profiles) != rd(bank / "profiles.json")["sha256"]:
                raise ValueError("Roster profile digest mismatch")
            proof = build(
                local,
                bank,
                team,
                swaps,
                root,
                cache if cache.is_dir() else bank / "joint",
                link=True,
                profiles=profiles if profiles.exists() else None,
            )
            if args.opening:
                graph = rd(team / "fixture.json")
                opening(graph, args.opening)
                (team / "fixture.json").write_text(
                    json.dumps(graph, separators=(",", ":"), ensure_ascii=False), "utf8"
                )
                proof.update(fixture=sha(team / "fixture.json"), opening=args.opening)
                (team / "team.json").write_text(
                    json.dumps(proof, separators=(",", ":"), ensure_ascii=False), "utf8"
                )
            for file in ("fixture.json", "team.json"):
                shutil.copyfile(team / file, dest / file)
            plan = None
            if args.plan:
                plan = dest / "plan.json"
                shutil.copyfile(args.plan, plan)
                if any(
                    int(s["card"]["characterId"]) not in proof["selected"] for s in rd(plan)["steps"]
                ):
                    raise ValueError("Plan contains student outside selected roster")
            save(
                dest / "scenario.json",
                dict(
                    scene=args.scene,
                    archive=ARCHIVE_SHA,
                    seed=row["seed"],
                    settings=row["runtime_settings"],
                    swaps=args.replace,
                    opening=args.opening,
                    plan=sha(plan) if plan else None,
                ),
            )
            for n in range(args.repeat):
                run = dest / ("run-%02d" % (n + 1))
                play(row, root, team, plan, run, args.checkpoint)
                members = [int(q["characterId"]) for q in rd(run / "numeric-logs.json")]
                if members != proof["selected"]:
                    raise ValueError("Native line-up mismatch: " + str(members))


if __name__ == "__main__":
    main()
