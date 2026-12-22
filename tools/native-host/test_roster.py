import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from additional_effects import inspect
from archive_students import unpack
from roster import BUNDLED_BANK, install_bank, opening, resolve_bank, students
from student_team import fields, node, num, update_references


def value(n):
    return {"hex": n.to_bytes(8, "little", signed=True).hex()}


def obj(i, kind, **values):
    return {"id": i, "type": kind, "fields": [{"name": k, "value": v} for k, v in values.items()]}


def graph():
    return {
        "nodes": [
            obj(
                0,
                "MX.Logic.Data.TeamSetting",
                LeaderCharacterServerId=value(57),
                SkillCardMulliganCharacterIds={"$ref": 1},
            ),
            obj(1, "list", _items={"$ref": 2}, _size=value(2), _version=value(2)),
            {"id": 2, "type": "System.Int64[], mscorlib", "items": [value(1), value(2)]},
            obj(3, "MX.Logic.Data.HeroSetting", HeroId=value(1)),
            obj(4, "MX.Logic.Data.HeroSetting", HeroId=value(2)),
        ]
    }


class RosterTests(unittest.TestCase):
    def test_existing_roster_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local = root / ".local/team-expansion-01/captured"
            portable = root / "bank"
            portable.mkdir()
            self.assertEqual(resolve_bank(root), portable)
            local.mkdir(parents=True)
            self.assertEqual(resolve_bank(root), local)
            self.assertEqual(resolve_bank(root, portable), portable.resolve())
            with self.assertRaises(FileNotFoundError):
                resolve_bank(root, root / "typo")
            with self.assertRaises(FileExistsError):
                install_bank(BUNDLED_BANK, local)

    def test_reject_incomplete_download_before_writing(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "wrong.zip"
            source.write_bytes(b"partial download")
            target = Path(td) / "bank"
            with self.assertRaises(ValueError):
                install_bank(source, target)
            self.assertFalse(target.exists())

    def test_bundled_roster_without_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bank = resolve_bank(root)
            self.assertEqual(resolve_bank(root), bank)
            ids = {hero for hero, *_ in students(bank)}
            self.assertEqual(len(ids), 270)
            self.assertIn(10122, ids)
            self.assertTrue((bank / "10122/dao-CH0294Ex01.json").is_file())

    def test_permutation_preserves_initial_order_and_slot_leader(self):
        g = graph()
        update_references(g, {1: 2, 2: 1}, {57: 81, 81: 57})
        self.assertEqual(num(fields(g["nodes"][0])["LeaderCharacterServerId"]), 81)
        self.assertEqual([num(v) for v in g["nodes"][2]["items"]], [2, 1])

    def test_opening_detaches_shared_array_and_checks_members(self):
        g = graph()
        for invalid in ([2, 2], [3], []):
            with self.assertRaises(ValueError):
                opening(g, invalid)
        opening(g, [2])
        lst = fields(g["nodes"][1])
        self.assertEqual(num(lst["_size"]), 1)
        self.assertEqual([num(v) for v in node(g, lst["_items"])["items"]], [2])
        self.assertEqual(len(g["nodes"][2]["items"]), 2)

    def test_nested_effect_groups(self):
        row = {"selection": {}, "nodes": [obj(0, "e", LogicEffectGroupId={"value": "A, B,C, A"})]}
        self.assertEqual(inspect([row])[1], {"A", "B", "C"})

    def test_no_escape_from_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with zipfile.ZipFile(folder / "bad.zip", "w") as f:
                f.writestr("../bad", "x")
            with self.assertRaises(ValueError):
                unpack(folder / "bad.zip", folder / "student")
            self.assertFalse((folder / "bad").exists())

    def test_combined_roster_and_mislabeled_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            bank = Path(tmp)
            (bank / "compressed").mkdir()
            for h in (5, 7, 8):
                receipt = {
                    "clock": {"hero": 7 if h == 8 else h},
                    "profile": {"SquadType": {"value": 1}, "DevName": str(h)},
                }
                data = {"receipt.json": json.dumps(receipt), "effects/verified.json": '{"missing":[]}'}
                if h == 5:
                    (bank / "5/effects").mkdir(parents=True)
                    for k, v in data.items():
                        (bank / "5" / k).write_text(v)
                else:
                    with zipfile.ZipFile(bank / "compressed" / f"{h}.zip", "w") as z:
                        for k, v in data.items():
                            z.writestr(k, v)
            iterator = students(bank)
            self.assertEqual(next(iterator), (5, 1, "5", 0))
            self.assertEqual(next(iterator), (7, 1, "7", 0))
            with self.assertRaises(ValueError):
                next(iterator)
