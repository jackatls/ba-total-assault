"""Build a private, offline native fixture from real roster rows and verified captured service data.
The source fixture and files are never edited. No automatic aliasing across distinct heroes.
"""

import argparse
import collections
import copy
import json
import os
import re
import shutil
import sqlite3
import struct
from pathlib import Path

from collect_student import rd, save, sha


def fields(n):
    return {
        v["name"].removesuffix(">k__BackingField").removeprefix("<"): v["value"] for v in n["fields"]
    }


def num(x):
    return int.from_bytes(bytes.fromhex(x["hex"]), "little", signed=True)


def put(x, val):
    x["hex"] = int(val).to_bytes(len(x["hex"]) // 2, "little", signed=True).hex()


def edit(node, **kwargs):
    a = fields(node)
    for k, v in kwargs.items():
        put(a[k], v)


def node(graph, val):
    q = graph["nodes"][val["$ref"]]
    assert q["id"] == val["$ref"]
    return q


def team(graph):
    return [n for n in graph["nodes"] if n["type"].split(",")[0] == "MX.Logic.Data.HeroSetting"]


def items(graph, lst):
    keys = fields(lst)
    return [node(graph, it) for it in node(graph, keys["_items"])["items"][: num(keys["_size"])]]


def ex_groups(buffer):
    """Read the EX group vector of a captured CharacterSkillListExcel row."""
    def u32(offset):
        return struct.unpack_from("<I", buffer, offset)[0]

    root = u32(0)
    vt = root - struct.unpack_from("<i", buffer, root)[0]
    # FlatBuffers field ordinal in the offline host's CharacterSkillListExcel.
    entry = 4 + 2 * 11
    if vt < 0 or struct.unpack_from("<H", buffer, vt)[0] < entry + 2:
        return []
    offset = struct.unpack_from("<H", buffer, vt + entry)[0]
    if not offset:
        return []
    ptr = root + offset
    vec = ptr + u32(ptr)
    size = u32(vec)
    if size > 10:
        raise ValueError("Unexpected EX slot vector")
    names = []
    for i in range(size):
        ptr = vec + 4 + 4 * i
        text = ptr + u32(ptr)
        end = text + 4 + u32(text)
        if end >= len(buffer) or buffer[end]:
            raise ValueError("Invalid EX group string")
        names.append(buffer[text + 4:end].decode("utf8"))
    return names


def selectable_slots(records, heroes):
    """Join selectable action DAOs to their parent and child slots in every form."""
    selectors = {}
    tables = collections.defaultdict(list)
    for row in records:
        if not row.get("nodes"):
            continue
        top = node(row, row["root"])
        kind = top["type"].split(",")[0]
        if kind == "MX.GameData.DAO.Battle.SelectExSkillActionDAO":
            d = fields(top)
            ls = fields(node(row, d["SelectableExSkillList"]))
            keys = node(row, ls["_items"])["items"][:num(ls["_size"])]
            selectors[d["SkillDataKey"]["value"]] = {num(v) for v in keys}
        elif kind == "MX.Data.Excel.CharacterSkillListExcel" and row["selection"].get("field") == "characterSkillDic":
            key = row["selection"]["key"]
            hero = num(fields(node(key, key["root"]))["Item1"])
            if hero in heroes:
                tables[hero].append(row)
    if not selectors:
        return {}
    result = {}
    for hero, forms in tables.items():
        slots, defined = set(), set()
        for row in forms:
            table = node(row, fields(node(row, row["root"]))["__p"])
            bb = node(row, fields(table)["bb"])
            raw = bytes.fromhex(node(row, fields(bb)["_buffer"])["hex"])
            for slot, name in enumerate(ex_groups(raw), start=11):
                if name and name != "EmptySkill":
                    defined.add(slot)
                if name in selectors:
                    slots.add(slot)
                    slots.update(selectors[name])
        if not slots <= defined:
            raise ValueError(f"{hero}: selectable EX refers to an undefined slot")
        if slots:
            result[hero] = sorted(slots)
    return result


def dictionary(graph, ref, kv):
    # Array slots, chains and free-list must agree. Use the existing array where possible.
    d = node(graph, ref)
    f = fields(d)
    bins = node(graph, f["_buckets"])["items"]
    entries = node(graph, f["_entries"])["items"]
    assert bins and len(bins) == len(entries) and num(f["_freeCount"]) == 0
    assert len(kv) == len(dict(kv))
    if len(bins) < len(kv):
        size = next(n for n in (3, 7, 17, 37, 89) if n >= len(kv))
        while len(bins) < size:
            bins.append(copy.deepcopy(bins[0]))
            obj = copy.deepcopy(node(graph, entries[0]))
            obj["id"] = len(graph["nodes"])
            graph["nodes"].append(obj)
            entries.append({"$ref": obj["id"]})
    for b in bins:
        put(b, 0)
    for i, ref in enumerate(entries):
        entry = node(graph, ref)
        if i < len(kv):
            key, value = kv[i]
            assert 0 < key < 2**31
            bucket = bins[key % len(bins)]
            edit(entry, hashCode=key, next=num(bucket) - 1, key=key, value=value)
            put(bucket, i + 1)
        else:
            edit(entry, hashCode=0, next=0, key=0, value=0)
    edit(d, _count=len(kv), _version=len(kv), _freeList=-1, _freeCount=0)
    for k, v in kv:
        index = num(bins[k % len(bins)]) - 1
        for _ in entries:
            assert 0 <= index < len(kv)
            row = fields(node(graph, entries[index]))
            if num(row["key"]) == k:
                assert num(row["value"]) == v
                break
            index = num(row["next"])
        else:
            raise ValueError("broken dictionary")


def one(db, table, fields, where, params, may_be_missing=False):
    rows = db.execute("select " + fields + " from " + table + " where " + where, params).fetchall()
    if not rows and may_be_missing:
        return None
    if len(rows) != 1:
        raise ValueError(f"expected a single {table} row, found {len(rows)}")
    return dict(rows[0])


def panel(db, g, u, receipt):
    a = fields(u)
    old = num(a["HeroId"])
    account = num(a["OwnerAccountId"])
    hero = int(receipt["profile"]["Id"])
    squad = receipt["profile"]["SquadType"]["value"]
    assert squad == num(a["EchelonSlotType"]), "wrong student role for formation slot"
    current = one(
        db,
        "Characters",
        "ServerId,UniqueId,Level,StarGrade,FavorRank,ExSkillLevel,PublicSkillLevel,PassiveSkillLevel,ExtraPassiveSkillLevel,PotentialStats,EquipmentServerIds",
        "AccountServerId=? and UniqueId=?",
        (account, hero),
    )
    sid = current["ServerId"]
    prior = num(a["ServerId"])
    potential = json.loads(current["PotentialStats"])
    stats = [(int(k), int(v)) for k, v in potential.items()]
    assert (
        {k for k, v in stats} == {1, 2, 3} and len(set(v for k, v in stats)) == 1 and stats[0][1] == 25
    ), "need native potential stat mapping for this profile"
    edit(
        u,
        HeroId=hero,
        ServerId=sid,
        Level=current["Level"],
        Grade=current["StarGrade"],
        FavorRank=current["FavorRank"],
    )
    favor = []
    for who in receipt["related"]:
        favor.append(
            (
                int(who),
                one(db, "Characters", "FavorRank", "AccountServerId=? and UniqueId=?", (account, who))[
                    "FavorRank"
                ],
            )
        )
    dictionary(g, a["FavorRankInfo"], favor)
    dictionary(g, a["PotentialStatLevelDict"], [(k, stats[0][1]) for k in (1, 2, 4)])
    hidden = sorted(
        {
            int(x.group(1))
            for name in receipt["groups"]
            if (x := re.search(r"HiddenPa+s+ive(\d+)$", name, re.I))
        }
    )
    assert hidden == list(range(1, len(hidden) + 1)) and len(hidden) <= 10
    skills = [
        (11, current["ExSkillLevel"]),
        (21, current["PassiveSkillLevel"]),
        (31, current["ExtraPassiveSkillLevel"]),
        (72, current["PublicSkillLevel"]),
    ]
    skills.extend((98 + i, 1) for i in hidden)
    dictionary(g, a["SkillLevelTable"], skills)
    equipment = json.loads(current["EquipmentServerIds"])
    slots = items(g, node(g, a["EquipmentSettings"]))
    equipids = []
    for eq, key in zip(slots, equipment, strict=True):
        r = one(
            db,
            "Equipments",
            "ServerId,UniqueId,Level,Tier",
            "AccountServerId=? and BoundCharacterServerId=? and ServerId=?",
            (account, sid, key),
        )
        edit(eq, **r)
        equipids.append(r["UniqueId"])
    weapon = one(
        db,
        "Weapons",
        "UniqueId,StarGrade,Level",
        "AccountServerId=? and BoundCharacterServerId=?",
        (account, sid),
    )
    gear = one(
        db,
        "Gears",
        "UniqueId,Tier,Level",
        "AccountServerId=? and BoundCharacterServerId=?",
        (account, sid),
        True,
    )
    edit(node(g, a["WeaponSetting"]), **weapon)
    edit(node(g, a["GearSetting"]), **(gear or dict(UniqueId=0, Tier=0, Level=0)))
    edit(node(g, a["CostumeSetting"]), UniqueId=0)
    return dict(
        old=old,
        new=hero,
        level=current["Level"],
        stars=current["StarGrade"],
        favor=favor,
        skills=skills,
        equipment=equipids,
        weapon=weapon,
        gear=gear,
        potentials=stats,
    ), (prior, sid)


def update_references(g, replacements, server_ids):
    # Apply each permutation in one pass. Never replace an already mapped ID again.
    for teamnode in g["nodes"]:
        if teamnode["type"].split(",")[0] != "MX.Logic.Data.TeamSetting":
            continue
        tf = fields(teamnode)
        leader = num(tf["LeaderCharacterServerId"])
        if leader in server_ids:
            put(tf["LeaderCharacterServerId"], server_ids[leader])
        if tf["SkillCardMulliganCharacterIds"] is None:
            continue
        m = fields(node(g, tf["SkillCardMulliganCharacterIds"]))
        for it in node(g, m["_items"])["items"][: num(m["_size"])]:
            key = num(it)
            if key in replacements:
                put(it, replacements[key])
            elif key in server_ids:
                put(it, server_ids[key])


def row_key(v):
    c = v["selection"]
    return (
        c.get("service") or c.get("repository"),
        c["field"],
        json.dumps(c.get("key"), sort_keys=True),
    )


def rows(obj):
    if obj.get("format") == "ba-managed-data-field-v1":
        return obj["rows"]
    if obj.get("format") == "ba-managed-data-row-v1":
        return [obj]
    return []


def build(base, bankdir, output, replacements, preset=None, cache=None, link=False, profiles=None):
    preset = preset or base / "geburah-offline-v5"
    pack = rd(preset / "pack.json")
    assert pack["format"] == "ba-native-scenario-pack-v5"
    inputs = {x["path"]: x["sha256"] for x in pack["files"]}
    fixture = preset / "scenario/fixture.json"
    assert sha(fixture) == inputs["scenario/fixture.json"]
    root = rd(fixture)
    ids = [num(fields(q)["HeroId"]) for q in team(root)]
    selected = [replacements.get(i, i) for i in ids]
    if not replacements or not set(replacements) <= set(ids) or len(set(selected)) != len(ids):
        raise ValueError("Invalid substitution or duplicate student. Original roster: " + str(ids))
    out = output.resolve()
    out.mkdir(exist_ok=False, parents=True)
    data = out / "data"
    data.mkdir()
    profile_path = profiles or base / "server/shittim.sqlite3"
    db = sqlite3.connect(profile_path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    known = {}
    added = []
    deps = []
    panels = []
    skipped = []
    duplicates = collections.Counter()
    server_ids = {}
    from summon_rows import summon_names

    summons = set()

    def merge(folder, hero, receipt):
        effects = rd(folder / "effects/verified.json")
        if effects["version"] != receipt["clock"]["version"] or effects["source"] != sha(
            folder / "receipt.json"
        ):
            raise ValueError("Effect manifest mismatch")
        if effects["missing"]:
            # Some referenced effects have fewer levels than the parent skill.
            # Do not fill in a value. An actual miss must still fail in the native runtime.
            skipped.append([str(hero) + "/effectLevels", effects["missing"]])
            print("Unresolved level queries", hero, len(effects["missing"]), flush=True)
        if not all(sha(folder / "effects" / k) == v for k, v in effects["files"].items()):
            raise ValueError("Effect digest mismatch")
        deps.append(
            dict(
                student=hero,
                receipt=sha(folder / "receipt.json"),
                version=receipt["clock"]["version"],
                effects=sha(folder / "effects/verified.json"),
            )
        )
        records = [folder / f for f in receipt["digests"]] + [
            folder / "effects" / f for f in effects["files"]
        ]
        optional = bankdir / "additional" / (str(hero) + ".json")
        report = optional.with_suffix(".proof.json")
        if report.exists():
            proof = rd(report)
            if (
                proof["hero"] != hero
                or proof["version"] != effects["version"]
                or proof["hash"] != sha(optional)
            ):
                raise ValueError("Invalid additional effect manifest")
            records.append(optional)
            deps[-1]["additional"] = proof["hash"]
        for path in records:
            fn = path.name
            obj = rd(path)
            if fn.startswith("dao-"):
                summons.update(summon_names(obj))
            for r in rows(obj):
                ix = row_key(r)
                if ix in known:
                    if r != known[ix]:
                        raise RuntimeError("Conflicting row " + str(hero) + " " + fn)
                    duplicates[fn] += 1
                    continue
                added.append(r)
                known[ix] = r
            if obj.get("missingKeys"):
                skipped.append([fn, obj["missingKeys"]])

    for f in sorted((preset / "data").glob("*.json")):
        assert sha(f) == inputs["data/" + f.name]
        if f.name in ("character-potential-zcache.json", "character-potential-zstatcache.json"):
            continue
        for r in rows(rd(f)):
            known[row_key(r)] = r
        (os.link if link else shutil.copyfile)(f, data / f.name)
    for extra in [bankdir / "extra", *sorted((bankdir / "dynamic").glob("*"))]:
        if not (extra / "proof.json").is_file():
            continue
        catalog = rd(extra / "proof.json")
        if cache and catalog["version"] != rd(cache / "proof.json")["version"]:
            raise ValueError("Effect cache version mismatch")
        for name, digest in catalog["hashes"].items():
            if sha(extra / name) != digest:
                raise ValueError("Extra effect digest mismatch")
            for r in rows(rd(extra / name)):
                ix = row_key(r)
                if ix in known:
                    if r != known[ix]:
                        raise ValueError("Conflicting native effect")
                else:
                    known[ix] = r
                    added.append(r)
    for u in team(root):
        old = num(fields(u)["HeroId"])
        if old not in replacements:
            continue
        hero = replacements[old]
        folder = bankdir / str(hero)
        if not (folder / "receipt.json").is_file():
            from archive_students import unpack

            archive = bankdir / "compressed" / (str(hero) + ".zip")
            if not archive.exists():
                raise ValueError(f"{hero}: no native capture in this bank")
            folder = out / "sources" / str(hero)
            unpack(archive, folder)
        receipt = rd(folder / "receipt.json")
        assert receipt["clock"]["hero"] == hero and receipt["clock"] == rd(folder / "source.json")
        assert all(sha(folder / name) == h for name, h in receipt["digests"].items())
        summary, (prev, new) = panel(db, root, u, receipt)
        panels.append(summary)
        server_ids[prev] = new
        if summary["gear"]:
            src = bankdir / "items"
            cert = rd(src / "proof.json")
            if cert["version"] != receipt["clock"]["version"]:
                raise ValueError("Gear version mismatch")
            for field, key in [
                ("gearDic", summary["gear"]["UniqueId"]),
                ("gearOptionDataInfoDic", hero),
            ]:
                matches = []
                for file in src.glob(field + "-*.json"):
                    if sha(file) != cert["hashes"][file.name]:
                        raise ValueError("Unverified gear data")
                    matches.extend(
                        r for r in rows(rd(file)) if num(r["selection"]["key"]["root"]) == key
                    )
                if len(matches) != 1:
                    raise ValueError("Missing or ambiguous gear " + str(key))
                r = matches[0]
                index = row_key(r)
                if index in known:
                    if known[index] != r:
                        raise ValueError("Conflicting gear data")
                else:
                    known[index] = r
                    added.append(r)
            file = "multifloor-gear-level-table.json"
            if not (data / file).exists():
                import zipfile

                from verify_offline_rosters import ARCHIVE_SHA, NAME

                archive = base / "private-release" / (NAME + ".zip")
                if sha(archive) != ARCHIVE_SHA:
                    raise ValueError("Wrong base package")
                with zipfile.ZipFile(archive) as z:
                    catalog = json.loads(z.read(NAME + "/catalog.json"))
                    (digest,) = {
                        scene["files"]["data/" + file]
                        for scene in catalog["scenarios"]
                        if "data/" + file in scene["files"]
                    }
                    (data / file).write_bytes(z.read(NAME + "/blobs/" + digest))
                    if sha(data / file) != digest:
                        raise ValueError("Invalid gear level table")
        for e in summary["equipment"]:
            for table in ("equipmentstattable", "equipmenttable"):
                name = f"{table}-{e}.json"
                if (data / name).exists():
                    continue
                src = bankdir / "items" / name
                cert = rd(src.parent / "proof.json")
                if cert["version"] != receipt["clock"]["version"] or sha(src) != cert["hashes"][name]:
                    raise ValueError("Unverified equipment " + name)
                obj = rd(src)
                if num(obj["selection"]["key"]["root"]) != e:
                    raise ValueError("Wrong equipment key")
                known[row_key(obj)] = obj
                shutil.copyfile(src, data / name)
        if hero in ids:
            # Keep the release's own skills for existing members even when rearranged.
            deps.append(
                dict(
                    student=hero,
                    receipt=sha(folder / "receipt.json"),
                    version=receipt["clock"]["version"],
                    definitions="original scenario",
                )
            )
        else:
            merge(folder, hero, receipt)
    db.close()
    loaded = set()
    while summons - loaded:
        name = min(summons - loaded)
        matches = [
            p
            for p in (bankdir / "summons").glob("*/receipt.json")
            if rd(p)["profile"]["DevName"] == name
        ]
        if not matches:
            matches = [
                p
                for p in (bankdir / "summons").glob("*/receipt.json")
                if rd(p)["profile"]["DevName"] == name + "_default"
            ]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous summon: " + name)
        src = matches[0].parent
        receipt = rd(matches[0])
        if not all(sha(src / k) == v for k, v in receipt["digests"].items()):
            raise ValueError("Summon digest mismatch")
        merge(src, receipt["clock"]["hero"], receipt)
        loaded.add(name)
    update_references(root, replacements, server_ids)
    if cache is None:
        if len(replacements) != 1:
            raise ValueError("Multiple recruits require a joint potential cache")
        cache = folder
    else:
        cert = rd(cache / "proof.json")
        if not all(d["version"] == cert["version"] for d in deps) or not all(
            sha(cache / k) == v for k, v in cert["hashes"].items()
        ):
            raise ValueError("Inconsistent potential cache")
    for src, dst in [
        ("potential", "character-potential-zcache"),
        ("bonuses", "character-potential-zstatcache"),
    ]:
        obj = rd(cache / (src + ".json"))
        if src == "potential":
            missing = set(selected) - {int(v["Id"]) for v in obj["selectedProperties"]}
            if missing:
                raise ValueError("Potential data missing for " + str(sorted(missing)))
        save(data / (dst + ".json"), obj)
    for i in range(0, len(added), 24):
        save(
            data / ("student-%04d.json" % i),
            dict(
                format="ba-managed-data-field-v1",
                rows=added[i : i + 24],
                minimalityVerified=False,
                sensitiveLocalOnly=True,
            ),
        )
    assert [num(fields(q)["HeroId"]) for q in team(root)] == selected
    # A level on the selector alone leaves its selected skills at level one.
    # Recruits inherit their own EX level. Keep original scenario members intact.
    panel_by_id = {p["new"]: p for p in panels}
    slots = selectable_slots(known.values(), panel_by_id.keys() - set(ids))
    for unit in team(root):
        hero = num(fields(unit)["HeroId"])
        if hero in slots:
            summary = panel_by_id[hero]
            values = dict(summary["skills"])
            for slot in slots[hero]:
                values.setdefault(slot, values[11])
            summary["skills"] = list(values.items())
            dictionary(root, fields(unit)["SkillLevelTable"], summary["skills"])
    root["restoreVerified"] = False
    observed = {tuple(v) for key, values in skipped if key.endswith("/effectLevels") for v in values}
    if observed:
        root["offlineObservedAbsentEffects"] = sorted(observed)
    root["offlineEffectRows"] = sum(
        1
        for r in known.values()
        if r["selection"].get("repository") == "MX.GameData.Repository.LogicEffectDAORepository"
        and r["selection"].get("kind") == "lru"
    )
    save(out / "fixture.json", root)
    proof = dict(
        initial=ids,
        selected=selected,
        source=sha(fixture),
        fixture=sha(out / "fixture.json"),
        dependencies=deps,
        panels=panels,
        added=len(added),
        missing=skipped,
        duplicates=dict(duplicates),
        build=sha(Path(__file__)),
        files={f.name: sha(f) for f in data.glob("*.json")},
        equivalence=False,
    )
    save(out / "team.json", proof)
    print("roster", selected, "new rows", len(added), "unresolved keys", len(skipped), flush=True)
    return proof


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkout", type=Path)
    p.add_argument("captures", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--replace", nargs=2, type=int, required=True, action="append", metavar=("BEFORE", "AFTER")
    )
    a = p.parse_args()
    assert __debug__ and len(dict(a.replace)) == len(a.replace)
    build(a.checkout.resolve() / ".local", a.captures.resolve(), a.output, dict(a.replace))
