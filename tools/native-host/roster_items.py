"""Capture the genuine equipment and unique item rows worn by the local account."""

import argparse
import sqlite3
from pathlib import Path

import collect_student as cap


def collect(checkout, dest):
    cap.repo = checkout
    dest.mkdir(exist_ok=True, parents=True)
    version = cap.rpc("info")["version"]
    local = checkout / ".local"
    db = sqlite3.connect((local / "server/shittim.sqlite3").as_uri() + "?mode=ro", uri=True)
    gear = db.execute(
        "SELECT DISTINCT g.UniqueId,c.UniqueId FROM Gears g JOIN Characters c "
        "ON g.BoundCharacterServerId=c.ServerId AND g.AccountServerId=c.AccountServerId"
    ).fetchall()
    equipment = db.execute(
        "SELECT DISTINCT UniqueId FROM Equipments WHERE BoundCharacterServerId>0"
    ).fetchall()
    db.close()
    files = {}
    for (item,) in equipment:
        for field in ("equipmentTable", "equipmentStatTable"):
            file = dest / (field.lower() + "-" + str(item) + ".json")
            data = cap.probe(
                "exportRow", service="MX.Data.EquipmentItemData", field=field, key=str(item)
            )
            if not data.get("root"):
                raise ValueError("Missing " + file.name)
            cap.save(file, data)
            files[file.name] = cap.sha(file)
    for field, column in [("gearDic", 0), ("gearOptionDataInfoDic", 1)]:
        keys = sorted({str(row[column]) for row in gear})
        for i in range(0, len(keys), 16):
            file = dest / (field + "-" + str(i) + ".json")
            data = cap.probe(
                "exportField", service="MX.Data.GearData", field=field, keys=keys[i : i + 16]
            )
            if data.get("missingKeys"):
                raise ValueError(str(data["missingKeys"]))
            cap.save(file, data)
            files[file.name] = cap.sha(file)
    cap.save(dest / "proof.json", dict(version=version, hashes=files))
    print("equipment", len(equipment), "unique items", len(gear))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    collect(args.checkout.resolve(), args.dest)
