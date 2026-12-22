"""Freeze only the combat fields used by the builder. No live DB or game at replay time."""

import argparse
import sqlite3
from pathlib import Path

from collect_student import rd, save, sha
from student_team import fields, num, team

COLUMNS = {
    "Characters": "ServerId,UniqueId,Level,StarGrade,FavorRank,ExSkillLevel,PublicSkillLevel,PassiveSkillLevel,ExtraPassiveSkillLevel,PotentialStats,EquipmentServerIds",
    "Equipments": "BoundCharacterServerId,ServerId,UniqueId,Level,Tier",
    "Weapons": "BoundCharacterServerId,UniqueId,StarGrade,Level",
    "Gears": "BoundCharacterServerId,UniqueId,Tier,Level",
}


def freeze(base, bank):
    original = rd(base / "geburah-offline-v5/scenario/fixture.json")
    (account,) = {num(fields(u)["OwnerAccountId"]) for u in team(original)}
    roster = {int(r["uniqueId"]) for r in rd(base / "geburah-tm-account-roster.json")}
    filename = bank / "profiles.db"
    if filename.exists() or (bank / "profiles.json").exists():
        raise FileExistsError("Profiles already frozen. Choose a new directory for a new snapshot.")
    bank.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect((base / "server/shittim.sqlite3").as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(filename)
    counts = {}
    try:
        src.execute("BEGIN")
        dst.execute("BEGIN")
        for table, spec in COLUMNS.items():
            columns = "AccountServerId," + spec
            rows = src.execute(
                f"SELECT {columns} FROM {table} WHERE AccountServerId=?", (account,)
            ).fetchall()
            if table == "Characters":
                if len(rows) != len(roster) or {r[2] for r in rows} != roster:
                    raise ValueError("Account roster changed")
            else:
                rows = [r for r in rows if r[1]]
            counts[table] = len(rows)
            dst.execute(f"CREATE TABLE {table} ({columns})")
            marks = ",".join("?" for _ in columns.split(","))
            dst.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        dst.commit()
    finally:
        src.close()
        dst.close()
    save(
        bank / "profiles.json",
        dict(sha256=sha(filename), counts=counts, source="local account combat fields"),
    )
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    freeze(args.checkout.resolve() / ".local", args.dest.resolve())
