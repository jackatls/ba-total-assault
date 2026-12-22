"""Install to a NEW local directory. The resulting archive, roster and runtime are private."""

import argparse
import json
import shutil
import zipfile
from pathlib import Path

from roster import HOST, rd, sha, students
from verify_offline_rosters import ARCHIVE_SHA, NAME

SOURCES = """run-battle.py restore-setting.py native_input.py ground_visual.py native_controls.py
managed_effects.py team_menu.py roster.py student_team.py collect_student.py archive_students.py
roster_cache.py student_effects.py summon_rows.py verify_offline_rosters.py verify_bank.py""".split()


def build_package(checkout, bank, root):
    local = checkout / ".local"
    src = local / "private-release" / (NAME + ".zip")
    if sha(src) != ARCHIVE_SHA or sha(bank / "profiles.db") != rd(bank / "profiles.json")["sha256"]:
        raise ValueError("Wrong release or account snapshot")
    root.mkdir(parents=True, exist_ok=False)

    def copy(f, target):
        if not f.is_file() or f.is_symlink():
            raise ValueError(f"Expected a regular file: {f.name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)

    archive = root / ".local/private-release" / src.name
    copy(src, archive)
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("Release copy mismatch")
    with zipfile.ZipFile(archive) as z:
        prefix = NAME + "/python/"
        for f in z.infolist():
            if f.filename.startswith(prefix) and not f.is_dir():
                target = root / "python" / f.filename[len(prefix) :]
                if not target.resolve().is_relative_to(root / "python"):
                    raise ValueError("Invalid Python path")
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(f) as source, target.open("xb") as out:
                    shutil.copyfileobj(source, out)
        rows = json.loads(z.read(NAME + "/catalog.json"))["scenarios"]
        (root / "scenes.txt").write_text(
            "".join(f"{r['id']}\t{r['mode']}\t{r['stageId']}\n" for r in rows), "utf8"
        )
    for name in SOURCES:
        copy(HOST / name, root / "host" / name)
    for f in (HOST / "examples").glob("roster-mika-*.json"):
        copy(f, root / "examples" / f.name)
    target = root / "bank"
    for item in ["profiles.db", "profiles.json"]:
        copy(bank / item, target / item)
    for sub in ["items", "summons", "dynamic", "all-potential", "extra", "additional"]:
        for f in (bank / sub).rglob("*.json"):
            copy(f, target / f.relative_to(bank))
    ids = sorted(rd(bank / "all-potential/proof.json")["ids"])
    for hero in ids:
        loose = bank / str(hero)
        if (loose / "receipt.json").is_file():
            for f in loose.rglob("*.json"):
                copy(f, target / f.relative_to(bank))
        else:
            f = bank / "compressed" / f"{hero}.zip"
            copy(f, target / f.relative_to(bank))
    roster = local / "geburah-tm-account-roster.json"
    if roster.is_file():
        names = {str(r["uniqueId"]): r["name"] for r in rd(roster) if int(r["uniqueId"]) in ids}
        (target / "names.json").write_text(json.dumps(names, ensure_ascii=False), "utf8")
    entries = list(students(target))
    if [s[0] for s in entries] != ids:
        raise ValueError("Incomplete roster")
    (root / "students.txt").write_text(
        "".join(f"{h}\t{'前排' if role == 1 else '后排'}\t{name}\n" for h, role, name, _ in entries),
        "utf-8-sig",
    )
    hashes = {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
    (root / "sha256.json").write_text(json.dumps(hashes, indent=2), "utf8")
    (root / "Run.cmd").write_bytes(
        b'@echo off\r\n"%~dp0python\\python.exe" -B "%~dp0host\\roster.py" "%~dp0." --bank "%~dp0bank" %*\r\n'
    )
    (root / "Start.cmd").write_bytes(
        b'@echo off\r\ncd /d "%~dp0"\r\npython\\python.exe -B host\\team_menu.py\r\npause\r\n'
    )
    print(root, len(rows), "scenes", len(ids), "students", len(hashes), "files")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    build_package(a.checkout.resolve(), a.bank.resolve(), a.output.resolve())
