"""Resumable capture. Keep only verified, compressed per-character exports on disk."""

import argparse
import contextlib
import json
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

import collect_student as cap
import roster_cache
import student_effects


def unpack(archive, dest):
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            target = (dest / item.filename).resolve()
            if not target.is_relative_to(dest.resolve()) or item.is_dir():
                raise ValueError("Invalid member path")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)


def run(checkout, bank, requested):
    cap.repo = checkout
    pool = bank / "compressed"
    pool.mkdir(exist_ok=True, parents=True)
    ids = [int(r["uniqueId"]) for r in cap.rd(checkout / ".local/geburah-tm-account-roster.json")]
    if not set(requested) <= set(ids):
        raise ValueError("Not in account")
    cache = bank / "all-potential"
    if not (cache / "proof.json").exists():
        roster_cache.capture(checkout, cache, ids)
    cert = cap.rd(cache / "proof.json")
    if cert["version"] != cap.rpc("info")["version"] or not all(
        cap.sha(cache / k) == v for k, v in cert["hashes"].items()
    ):
        raise ValueError("Potential version mismatch")
    shared = {k: cap.rd(cache / (k + ".json")) for k in ("potential", "bonuses")}
    failures = 0
    for hero in requested or sorted(ids):
        target = pool / (str(hero) + ".zip")
        if target.exists() or (bank / str(hero) / "effects/verified.json").is_file():
            continue
        if shutil.disk_usage(pool).free < 160 * 2**20:
            raise OSError("Low disk space. Resume after freeing space")
        start = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(dir=pool) as work:
                folder = Path(work) / str(hero)
                with (
                    (Path(work) / "progress.txt").open("w", encoding="utf8") as detail,
                    contextlib.redirect_stdout(detail),
                ):
                    cap.collect(folder.parent, hero, [], shared)
                    student_effects.collect(folder)
                proof = cap.rd(folder / "effects/verified.json")
                if proof["version"] != cert["version"]:
                    raise ValueError("Client version changed")
                temp = Path(work) / "capture.zip"
                with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as z:
                    for file in sorted(folder.rglob("*.json")):
                        z.write(file, file.relative_to(folder))
                with zipfile.ZipFile(temp) as z:
                    if z.testzip() is not None:
                        raise ValueError("Failed archive verification")
                info = dict(
                    hero=hero,
                    sha256=cap.sha(temp),
                    effects=proof["exported"],
                    missing=len(proof["missing"]),
                    version=proof["version"],
                )
                temp.rename(target)
                failures = 0
        except Exception as e:
            info = dict(hero=hero, error=type(e).__name__, message=str(e)[:165])
            failures += 1
        info["seconds"] = round(time.monotonic() - start, 2)
        print(json.dumps(info), flush=True)
        with (pool / "progress.jsonl").open("a", encoding="utf8") as log:
            log.write(json.dumps(info) + "\n")
        if failures >= 4:
            raise RuntimeError("Repeated capture errors. Check local control service.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    p.add_argument("ids", type=int, nargs="*")
    a = p.parse_args()
    run(a.checkout.resolve(), a.bank.resolve(), a.ids)
