import json
import random
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from ba_axis import auto_input, axis_digest, axis_output, compare_reports, make_plan, normalize, perturb, previous_settlement, read_starting_hand, save_evidence, verify_report
from desktop_video import import_video, to_draft
from native_input import set_starting_hand
from restart_rules import calibrate_rule
from video_retest import review_edits, revised_plan, review_comparison


class AxisContractTests(unittest.TestCase):
    def test_continuation_rejects_mismatched_stage_and_same_formation(self):
        source = {"format": "ba-axis-evidence-v1", "status": "passed", "raidStage": "7", "raidRoster": ["1", "2"],
                  "trials": [{"valid": True, "clear": False, "raidSettlement": {"hp": 500}}]}
        self.assertEqual(previous_settlement(source, {"mode": "raid", "stageId": 7}, ["1", "3"]), {"hp": 500})
        with self.assertRaisesRegex(ValueError, "formation"):
            previous_settlement(source, {"mode": "raid", "stageId": 7}, ["2", "1"])
        with self.assertRaisesRegex(ValueError, "matched"):
            previous_settlement(source, {"mode": "raid", "stageId": 8}, ["1", "3"])

    def test_recorded_frame_guides_search_without_pinning_it(self):
        steps = [{"atFrame": 100, "characterId": "1"},
                 {"atFrame": 200, "characterId": "1", "lockFrame": True, "target": {"self": True}}]
        draft = normalize({"steps": steps}, "test", ["1"], 360, soft=True)
        self.assertEqual(draft["steps"][0]["preferredFrame"], 100)
        self.assertIsNone(draft["steps"][0]["atFrame"])
        self.assertEqual(draft["steps"][1]["atFrame"], 200)
        first, second = make_plan(draft, "7", random.Random(0), 0, 360, keep_hints=True)["steps"]
        self.assertEqual((first["atFrame"], first["inputTiming"]), (100, "window"))
        self.assertEqual((second["atFrame"], second["inputTiming"]), (200, "recorded"))
        self.assertTrue(second["lockFrame"])
        starts = {make_plan(draft, "7", random.Random(seed), 0, 360)["steps"][0]["atFrame"]
                  for seed in range(12)}
        self.assertGreater(len(starts), 1)

    def test_desktop_clock_evidence_keeps_uncertain_actions_editable(self):
        events = [{"frame": 200, "segment_index": 0, "role_id": "7",
                   "battle_time_seconds": 234.5, "boss_hp": 600,
                   "boss_hp_bars": 12, "boss_hp_bars_score": 0.98, "hp_unit": "bars",
                   "redirect_target_name": "Target hint"},
                  {"frame": 320, "segment_index": 0, "role_id": "unknown"}]
        video = to_draft({"events": events}, "test", ["7", "8"], 7200, {"7": "皋月"},
                         [[100, 80], [300, 260]], 0, 30)
        first, second = video["steps"]
        self.assertEqual(first["preferredFrame"], 170)
        self.assertEqual(first["window"], [140, 200])
        self.assertEqual(first["evidence"][0]["redirect_target_name"], "Target hint")
        self.assertEqual(first["evidence"][0]["boss_hp_bars"], 12)
        self.assertNotIn("target", first)
        self.assertIsNone(second["characterId"])
        self.assertEqual(second["window"], [140, 7200])

    def test_desktop_review_can_join_fragments_of_one_fight(self):
        events = [{"frame": 90 * (segment + 1), "segment_index": segment, "role_id": "7"}
                  for segment in range(3)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "desktop.json"
            path.write_text(json.dumps({"video_id": "clip", "events": events}))
            args = Namespace(input=path, names=None, clock=None, scene="test", segment=[1, 2],
                             tolerance=30)
            video = import_video(args, ["7"], 5400, {})
        self.assertEqual(video["source"]["segments"], [1, 2])
        self.assertEqual([step["evidence"][0]["frame"] for step in video["steps"]], [180, 270])
        review = {"videoId": "clip", "segments": [1, 2], "edits": [
            {"step": "video-002", "videoFrame": 270, "characterId": "7", "reason": "After transition"}
        ]}
        edits, _ = review_edits(review, video, video, axis_digest(video))
        self.assertEqual(edits["video-002"][1]["evidence"][0]["segment_index"], 2)
        with self.assertRaisesRegex(ValueError, "another video result or segment"):
            review_edits({**review, "segments": [1]}, video, video, axis_digest(video))
        with self.assertRaisesRegex(ValueError, "distinct Desktop segments"):
            to_draft({"events": events}, "test", ["7"], 5400, {}, [], [2, 1], 30)

    def test_video_review_retimes_acceptance_and_preserves_the_prefix(self):
        plan = {"steps": [
            {"id": "first", "atFrame": 22, "latestFrame": 30, "card": {"characterId": "8"}},
            {"id": "edit", "atFrame": 90, "latestFrame": 120, "card": {"characterId": "7"}},
        ], "restart": {"rules": ["old"]}}
        video = to_draft({"events": [{"frame": 200, "role_id": "7"}]}, "test", ["7", "8"], 360, {},
                         [[190, 90], [210, 110]], 0, 30)
        video["source"] = {"videoId": "source-clip"}
        review = {"videoId": "source-clip", "axisSha256": axis_digest(plan), "edits": [
            {"step": "edit", "videoFrame": 200, "alignAcceptedFrame": True, "reason": "Confirmed throw in footage"}
        ]}
        edits, opening = review_edits(review, video, plan, axis_digest(plan))
        self.assertIsNone(opening)
        cast = {"step": "edit", "inputFrame": 91, "acceptedFrame": 94}
        before = {"casts": [cast]}
        candidate, changes = revised_plan(plan, edits, before, 360, auto_input)
        self.assertEqual(plan["steps"][1]["atFrame"], 90)
        self.assertEqual(candidate["steps"][0], plan["steps"][0])
        self.assertEqual(candidate["steps"][1]["atFrame"], 97)
        self.assertNotIn("restart", candidate)
        out = review_comparison(changes, before, {"casts": [{**cast, "acceptedFrame": 100}]}, 2)
        self.assertEqual(out[0]["acceptanceFrameError"], [-6, 0])
        self.assertTrue(out[0]["alignmentVerified"])
        with self.assertRaisesRegex(ValueError, "different axis"):
            review_edits({**review, "axisSha256": "old"}, video, plan, axis_digest(plan))
        video["steps"][0]["evidence"][0]["clockMethod"] = "displayed_countdown"
        with self.assertRaisesRegex(ValueError, "clock anchors"):
            review_edits(review, video, plan, axis_digest(plan))

    def test_native_starting_hand_clones_shared_array_and_reads_before_first_input(self):
        fixture = {"root": {"$ref": 0}, "nodes": [
            {"fields": [{"name": "<LeftTeam>k__BackingField", "value": {"$ref": 1}}]},
            {"type": "MX.Logic.Data.TeamSetting, BlueArchive", "fields": [
                {"name": "<SkillCardMulliganCharacterIds>k__BackingField", "value": {"$ref": 2}}]},
            {"type": "System.Collections.Generic.List`1[[System.Int64, mscorlib]], mscorlib",
             "fields": [{"name": "_items", "value": {"$ref": 3}},
                        {"name": "_size", "value": {"kind": "value", "type": "System.Int32, mscorlib",
                                                    "hex": "00000000"}}]},
            {"id": 3, "type": "System.Int64[], mscorlib", "kind": "array", "items": []},
        ]}
        set_starting_hand(fixture, ["10059", "10096", "10035"])
        self.assertEqual(fixture["nodes"][1]["fields"][0]["value"], {"$ref": 5})
        self.assertEqual(fixture["nodes"][3]["items"], [])
        self.assertEqual([int.from_bytes(bytes.fromhex(x["hex"]), "little") for x in fixture["nodes"][4]["items"]],
                         [10059, 10096, 10035])
        states = [{"battle": {"CurrentFrame": 0}, "cards": {"hand": [{"card": None}]}},
                  {"battle": {"CurrentFrame": 70}, "cards": {"hand": [{"card": {"CharacterId": 10059}}]}}]
        self.assertEqual(read_starting_hand(states, 80), {"frame": 70, "characterIds": ["10059"]})
        self.assertIsNone(read_starting_hand(states, 69))

    def test_partial_recording_uses_captured_roster_and_keeps_known_actions(self):
        source = {"steps": [{"atFrame": 100, "characterId": "1", "target": "auto"},
                            {"window": [150, 190], "targetCandidates": [{"characterId": "2"}]},
                            {"atFrame": 300, "characterId": "1", "target": {"self": True}}]}
        draft = normalize(source, "test", ["1", "2", "3"], 360)
        plan = make_plan(draft, "7", random.Random(0), 0, 360)
        self.assertEqual([x["atFrame"] for x in (plan["steps"][0],plan["steps"][2])], [100, 300])
        self.assertIn(plan["steps"][1]["card"]["characterId"], draft["roster"])
        self.assertEqual(plan["steps"][1]["target"], {"characterId":"2"})
        self.assertGreaterEqual(plan["steps"][1]["atFrame"], 150)
        self.assertLess(plan["steps"][1]["atFrame"], 190)

    def test_target_commit_evidence_and_seed_paired_diff(self):
        plan = {"steps": [{"id":"a","card":{"characterId":"7"},"atFrame":23,"latestFrame":40,"target":{"characterId":"8"}}]}
        cast = {"step":"a","mode":"explicit","characterId":"7","inputFrame":23,"acceptedFrame":24,
                "targets":[{"name":"真纪","entityId":16,"nativeName":"Maki"}]}
        def trial(seed, frame):
            return {"seed":seed,"delay":0,"valid":True,"clear":False,"fitness":4,"nativeCalls":1,
                    "objective":"raid-progress","failure":None,"casts":[{**cast,"acceptedFrame":frame}]}
        result = verify_report(plan, [trial(1,24)], {"7":"皋月","8":"真纪"}, False)
        with tempfile.TemporaryDirectory() as tmp:
            save_evidence(Path(tmp),result)
            self.assertIn("真纪", (Path(tmp)/"axis.md").read_text(encoding="utf-8"))
        comparison = compare_reports(result, {"trials":[trial(1,25),trial(2,23)]})
        self.assertEqual(comparison["sameSeedPairs"][0]["firstCastDifference"][1]["acceptedFrame"],25)
        self.assertEqual(comparison["unpairedRight"],[(2,0)])
        self.assertEqual(perturb(plan,4)["steps"][0]["latestFrame"],40)

    def test_right_bar_rule_is_frozen_before_heldout_and_stays_disarmed_on_false_restart(self):
        def report(key, good, bad):
            def trial(label, fitness, bars):
                return {"trialId": key + label, "valid": True, "fitness": fitness,
                        "bossBarTrace": [{"frame": frame, "bars": bars} for frame in (31, 32, 33)]}
            return {"axisSha256": "axis", "summary": {"objective": "client-score"},
                    "trials": [trial("-good", 950, good), trial("-bad", 790, bad)]}
        common = (31, 33), 900, 1, 3, 0.95, "hp-bars"
        fitted = calibrate_rule(report("fit", 12, 19), report("fresh", 11, 20), *common)
        self.assertEqual(fitted["rules"][0]["metric"], "hp-bars")
        self.assertEqual(fitted["rules"][0]["maxReading"], 12)
        failed = calibrate_rule(report("fit", 12, 19), report("fresh", 15, 20), *common)
        self.assertFalse(failed["rules"])
        self.assertEqual(failed["holdout"]["wouldRestartGood"], 1)

    def test_generated_axis_carries_restart_and_fits_paired_readings(self):
        axis = axis_output({"steps": []})
        self.assertEqual(axis["restart"]["axisSha256"], axis_digest(axis))
        self.assertIn("late_cast", axis["restart"]["recoverable"])
        self.assertFalse(axis["restart"]["rules"])
        def attempt(name, score, bars, hp):
            return {"trialId": name, "valid": True, "fitness": score,
                    "bossBarTrace": [{"frame": frame, "bars": bars} for frame in (101, 103, 105)],
                    "bossTrace": [{"frame": frame, "hp": hp} for frame in (101, 103, 105)]}
        def report(name):
            return {"axisSha256": axis_digest(axis), "summary": {"objective": "client-score"},
                    "trials": [attempt(name + "good", 100, 10, 800), attempt(name + "bad", 90, 18, 1500)]}
        rule = calibrate_rule(report("fit"), report("holdout"), None, 95, 1, 3, .95, hp_margin=100)
        self.assertEqual(rule["status"], "passed")
        self.assertEqual(rule["rules"][0]["metric"], "both")
        self.assertEqual(rule["rules"][0]["maxHp"], 800)


if __name__ == "__main__":
    unittest.main()
