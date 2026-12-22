"""Resolve effect groups that the release host actually requested at runtime."""

import argparse
import json
from pathlib import Path

import collect_student as cap
from student_effects import pair


def collect(checkout, bank, traces, output, groups=()):
    cap.repo = checkout
    version = cap.rpc("info")["version"]
    if version != cap.rd(bank / "all-potential/proof.json")["version"]:
        raise ValueError("Client version mismatch")
    needs = {(group, level) for group in groups for level in range(1, 11)}
    for file in traces:
        reads = []
        for raw in file.read_bytes().splitlines():
            data = json.loads(raw).get("trace", {}).get("payload", {})
            if data.get("event") == "effect_lookup":
                reads.append((data["group"], data["level"]))
            if data.get("event") == "null_reference" and reads:
                needs.add(reads[-1])
    if not needs:
        raise ValueError("No observed faults in supplied trace")
    folder = bank / "dynamic" / output
    folder.mkdir(exist_ok=True, parents=True)
    hashes = {}
    for i, group in enumerate(sorted({g for g, l in needs})):
        levels = sorted(set(range(1, 11)) | {l for g, l in needs if g == group})
        response = cap.probe("exportLogicEffects", requests=[dict(group=group, level=l) for l in levels])
        if sorted(
            [pair(r) for r in response["rows"]]
            + [(v["group"], v["level"]) for v in response["missingKeys"]]
        ) != [(group, l) for l in levels]:
            raise ValueError("Effect lookup response mismatch")
        f = folder / ("group-%03d.json" % i)
        cap.save(f, response)
        hashes[f.name] = cap.sha(f)
        print(group, len(response["rows"]), flush=True)
    cap.save(
        folder / "proof.json",
        dict(
            version=version, hashes=hashes, required=sorted(needs), traces=[cap.sha(t) for t in traces]
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("bank", type=Path)
    p.add_argument("name")
    p.add_argument("traces", type=Path, nargs="*")
    p.add_argument("--groups-file", type=Path, help="JSON array of observed effect group names")
    p.add_argument(
        "--group",
        action="append",
        default=[],
        help="Observed runtime service group, query levels 1 through 10",
    )
    a = p.parse_args()
    if not a.name.isalnum():
        p.error("Invalid output name")
    if a.groups_file:
        names = cap.rd(a.groups_file)
        if not isinstance(names, list) or not all(isinstance(k, str) and k for k in names):
            p.error("Expected an array of group names")
        a.group.extend(names)
    collect(a.checkout.resolve(), a.bank.resolve(), a.traces, a.name, a.group)
