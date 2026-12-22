"""Capture a student's original data service rows through the existing local control session.
No simulation RPCs, UI input, save changes or remote calls. The output is local only.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path


def rd(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(f, v):
    if f.is_file():
        if rd(f) != v:
            raise ValueError("Refusing to replace changed data: " + str(f))
        return
    with f.open("x", encoding="utf8") as q:
        json.dump(v, q, ensure_ascii=False, separators=(",", ":"))


import urllib.parse
import urllib.request


def rpc(method, *args):
    state = rd(repo / "portable-kit/.local/ba-control/session.json")
    u = urllib.parse.urlparse(state["url"])
    assert u.hostname in ("127.0.0.1", "localhost", "::1") and u.scheme == "http" and not u.username
    q = urllib.request.Request(
        state["url"] + "/rpc",
        data=json.dumps(dict(method=method, args=args)).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + state["token"]},
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=30) as f:
        x = json.load(f)
    if not x.get("ok"):
        raise RuntimeError(str(x.get("error", {}).get("message", "RPC failed"))[:135])
    return x["result"]


def probe(k, **opts):
    return rpc("runtimedata", k, opts)


C = "MX.Data.CharacterData"
S = "MX.Data.SkillData"


def collect(base, hero, refs, shared=None, npc=False):
    key = str(hero)
    base.mkdir(exist_ok=True, parents=True)
    folder = base / key
    folder.mkdir(exist_ok=True)
    info = rpc("info")
    release = info["version"]
    clock = dict(version=release, agent=info.get("sourceSha256"), hero=hero)
    save(folder / "source.json", clock)

    def get(name, op, **kw):
        f = folder / (name + ".json")
        if f.exists():
            return rd(f)
        if shared is not None and name.startswith("personalities-"):
            if name not in shared:
                shared[name] = probe(op, **kw)
            save(f, shared[name])
            return shared[name]
        v = probe(op, **kw)
        save(f, v)
        return v

    chosen = get(
        "character",
        "rows",
        service=C,
        field="characterDic",
        keys=[key],
        properties=[
            "Id",
            "DevName",
            "SpawnTemplateId",
            "CharacterAIId",
            "ExternalBTId",
            "PersonalityId",
            "SquadType",
            "TacticRole",
        ],
    )
    (v,) = chosen["rows"]
    props = v["values"]
    assert int(props["Id"]) == hero
    print(key, props, flush=True)
    skills = get("groups", "skillGroups", groups=[key])["groups"]
    if not skills and not npc:
        raise ValueError("No skills for student " + key)
    for group in skills:
        assert re.fullmatch("[A-Za-z0-9_]+", group)
        data = get("dao-" + group, "exportSkillLogic", key=group)
        print(group, len(data["rows"]), flush=True)
    for field in [
        "characterDic",
        "statDic",
        "defaultCostumeDictionary",
        "transcendenceDic",
        "characterExternalBTDic",
    ]:
        get(field, "exportField", service=C, field=field, keys=[key])
    for field, prop in [("characterSpawnTempleteIdDic", "SpawnTemplateId"), ("aiDic", "CharacterAIId")]:
        get(field, "exportField", service=C, field=field, keys=[str(props[prop])])
    get(
        "characterSkillDic", "exportField", service=C, field="characterSkillDic", where=dict(Item1=[key])
    )
    get("weaponDic", "exportField", service="MX.Data.WeaponData", field="weaponDic", keys=[key])
    if skills:
        get("skillBulletTypeTable", "exportField", service=S, field="skillBulletTypeTable", keys=skills)
    for i in range(0, len(skills), 6):
        get(
            "skills-" + str(i),
            "exportField",
            service=S,
            field="skillData",
            where=dict(Item1=skills[i : i + 6]),
        )
    if npc:
        save(
            folder / "receipt.json",
            dict(
                clock=clock,
                profile=props,
                groups=skills,
                digests={
                    f.name: sha(f) for f in sorted(folder.glob("*.json")) if f.name != "receipt.json"
                },
            ),
        )
        return
    roster = [str(r["uniqueId"]) for r in rd(repo / ".local/geburah-tm-account-roster.json")]
    same = []
    for offset in range(0, len(roster), 120):
        page = get(
            "personalities-" + str(offset),
            "rows",
            service=C,
            field="characterDic",
            keys=roster[offset : offset + 120],
            properties=["Id", "PersonalityId"],
            limit=128,
        )
        same.extend(
            str(r["key"]) for r in page["rows"] if r["values"]["PersonalityId"] == props["PersonalityId"]
        )
    assert key in same
    get("rewardTable", "exportField", service="MX.Data.FavorData", field="rewardTable", keys=same)
    spec = rd(repo / "tools/native-host/examples/geburah-torment-selections.json")
    settings = [r for r in spec if r["action"] == "exportExcelCache"]
    a, b = [r["options"] for r in settings]
    a["filters"]["Id"] = sorted(set(map(str, refs)) | {key})
    cache = get("potential", "exportExcelCache", **a) if shared is None else shared["potential"]
    b["filters"]["PotentialStatGroupId"] = sorted(
        {str(s["PotentialStatGroupId"]) for s in cache["selectedProperties"]}
    )
    bonus = get("bonuses", "exportExcelCache", **b) if shared is None else shared["bonuses"]
    assert any(str(row["Id"]) == key for row in cache["selectedProperties"])
    details = dict(
        clock=clock,
        profile=props,
        related=sorted(map(int, same)),
        groups=skills,
        potential=cache["selectedRows"],
        bonus=bonus["selectedRows"],
        digests={f.name: sha(f) for f in sorted(folder.glob("*.json")) if f.name != "receipt.json"},
    )
    save(folder / "receipt.json", details)
    print("complete", key, len(skills), len(details["digests"]), details["related"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("students", type=int, nargs="+")
    args = p.parse_args()
    repo = args.checkout.resolve()
    refs = [r["uniqueId"] for r in rd(repo / ".local/geburah-tm-account-roster.json")]
    assert set(args.students) <= set(refs)
    preset = rd(repo / ".local/geburah-tm-fixture-01.json")
    old = [
        int.from_bytes(bytes.fromhex(f["value"]["hex"]), "little")
        for n in preset["nodes"]
        if n["type"].split(",")[0] == "MX.Logic.Data.HeroSetting"
        for f in n["fields"]
        if f["name"] == "<HeroId>k__BackingField"
    ]
    for hero in args.students:
        collect(args.output.resolve(), hero, old)
