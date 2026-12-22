"""Read the private client's native potential cache for a specified roster, once."""

import argparse
from pathlib import Path

import collect_student as cap
from collect_student import rd, save, sha


def capture(checkout, folder, ids):
    cap.repo = checkout
    version = cap.rpc("info")["version"]
    spec = rd(checkout / "tools/native-host/examples/geburah-torment-selections.json")
    students, levels = [s["options"] for s in spec if s["action"] == "exportExcelCache"]
    if len(set(ids)) > 256:
        students["filters"] = dict(PotentialStatBonusRateType=[1, 2, 3])
    else:
        students["filters"]["Id"] = sorted(map(str, set(ids)))
    a = cap.probe("exportExcelCache", **students)
    if not set(ids).issubset({int(row["Id"]) for row in a["selectedProperties"]}):
        raise ValueError("Incomplete native potential table")
    groups = sorted({str(row["PotentialStatGroupId"]) for row in a["selectedProperties"]})
    levels["filters"]["PotentialStatGroupId"] = groups
    b = cap.probe("exportExcelCache", **levels)
    if {str(row["PotentialStatGroupId"]) for row in b["selectedProperties"]} != set(groups):
        raise ValueError("Missing native potential level")
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "potential.json", a)
    save(folder / "bonuses.json", b)
    save(
        folder / "proof.json",
        dict(
            version=version,
            ids=sorted(set(ids)),
            hashes={f: sha(folder / f) for f in ("potential.json", "bonuses.json")},
        ),
    )
    print("potential", len(set(ids)), a["selectedRows"], b["selectedRows"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("ids", type=int, nargs="+")
    args = p.parse_args()
    capture(args.checkout.resolve(), args.output, args.ids)
