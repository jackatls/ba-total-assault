"""Complete and verify Blue Archive axes with the standalone native host."""
import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
HOST = ROOT.parent / "native-host"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HOST))
from desktop_video import add_arguments as add_video_arguments, import_video
from search_objective import score_native_result
from restart_rules import calibrate_rule
from video_retest import review_edits, revised_plan, review_comparison

VERSION = 1
NAMES = {"10105": "偶像玛丽", "10007": "真纪", "10106": "偶像樱子",
         "16016": "偶像美弥", "20027": "泳装白子", "20040": "皋月"}
INPUT_FAILURES = ("Native card missed legal input window", "Native replay card not ready",
                  "Native replay input frame missed", "Unexpected native skill acceptance",
                  "Native skill acceptance timed out", "Native skill accepted after deadline",
                  "Submitted inputs do not match original accepted cost-use records",
                  "Native replay target absent or ambiguous", "Native target not unique")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def axis_digest(plan):
    return digest({k: v for k, v in plan.items() if k != "restart"})


def axis_output(plan):
    return {"restart": {"schemaVersion": 1, "rules": [], "metric": "both",
                        "status": "needs-paired-calibration", "axisSha256": axis_digest(plan),
                        "recoverable": ["late_cast", "unconfirmed_target_screen", "result_below_goal"]}, **plan}


def save(path, value):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def int_range(value, start, end, name):
    if type(value) is not int or not start <= value <= end:
        raise ValueError(f"{name} must be an integer in [{start}, {end}]")
    return value


def load_pack(root, scene_id):
    catalog = read(root / "catalog.json")
    if catalog.get("format") != "ba-offline-multimode-v1":
        raise ValueError("Use the extracted BA Windows multi-scenario offline pack")
    rows = {r["id"]: r for r in catalog["scenarios"]}
    if scene_id is None:
        return rows
    if scene_id not in rows:
        raise ValueError(f"Unknown scenario {scene_id}; use list")
    row = rows[scene_id]
    files = row["files"]
    fixture = read(root / "blobs" / files["scenario/fixture.json"])
    meta = fixture.get("sourceFactory", {})
    formation = meta.get("formation") or {}
    actors = formation.get("main", []) + formation.get("support", [])
    plan_hash = files.get("scenario/plan.json")
    plan = read(root / "blobs" / plan_hash) if plan_hash else {"steps": []}
    if not actors:
        actors = [step["card"]["characterId"] for step in plan["steps"]]
    seconds = meta.get("stage", {}).get("BattleDuration")
    duration = seconds * 30 if type(seconds) is int and 0 < seconds <= 1200 else 7200
    return row, list(dict.fromkeys(map(str, actors))), max(row["reference_frames"], duration), plan


def frame_bounds(value, duration):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("window must be [firstInputFrame, lastAcceptanceFrame]")
    first = int_range(value[0], 0, duration, "first input frame")
    last = int_range(value[1], first, duration, "last acceptance frame")
    return first, last


def optional_character(step):
    card = step.get("card") or {}
    actor = step.get("characterId", card.get("characterId"))
    return str(actor) if actor not in (None, "", "?") else None


def starting_hand(ids, roster):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 3
            or any(not isinstance(x, (str, int)) or isinstance(x, bool) for x in ids)):
        raise ValueError("Starting hand needs one to three roster character IDs")
    hand = list(map(str, ids))
    if len(set(hand)) != len(hand) or any(x not in roster for x in hand):
        raise ValueError("Starting hand needs distinct characters on the captured roster")
    return hand


def normalize(doc, scene_id, roster, duration, soft=False):
    if not isinstance(doc, dict) or not isinstance(doc.get("steps", []), list):
        raise ValueError("An axis is a JSON object with a steps array")
    if doc.get("controls"):
        raise ValueError("This CLI requires an axis without additional native control events")
    if doc.get("scenario") not in (None, scene_id):
        raise ValueError("Axis scenario differs from the selected fixture")
    steps = doc.get("steps", [])
    if len(steps) > 256:
        raise ValueError("At most 256 input actions are supported")
    normalized = []
    ids = set()
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError("Steps must be JSON objects")
        name = str(step.get("id", f"ex-{index+1:03}"))
        if name in ids:
            raise ValueError(f"Duplicate step id {name}")
        ids.add(name)
        actor = optional_character(step)
        if actor and actor not in roster:
            raise ValueError(f"{name}: {actor} is outside the captured roster")
        recorded = step.get("atFrame")
        if recorded is not None:
            recorded = int_range(recorded, 0, duration, f"{name} input frame")
        if "window" in step:
            lo, hi = frame_bounds(step["window"], duration)
        elif recorded is not None:
            lo, hi = frame_bounds([recorded, step.get("latestFrame", min(duration, recorded + 30))], duration)
        else:
            earlier = next((s["atFrame"] for s in reversed(steps[:index]) if s.get("atFrame") is not None), 0)
            later = next((s["atFrame"] for s in steps[index+1:] if s.get("atFrame") is not None), duration)
            lo, hi = frame_bounds([earlier, later], duration)
        if recorded is not None and not lo <= recorded <= hi:
            raise ValueError(f"{name}: atFrame is outside its window")
        preferred = step.get("preferredFrame")
        if step.get("lockFrame") and recorded is None:
            raise ValueError(f"{name}: lockFrame requires atFrame")
        if preferred is not None:
            int_range(preferred, lo, hi, f"{name} preferred frame")
        targets = step.get("targetCandidates", [])
        if not isinstance(targets, list):
            raise ValueError(f"{name}: targetCandidates must be a list")
        target = step.get("target")
        raw = step.get("nativeInput")
        if raw is not None and not isinstance(raw, dict):
            raise ValueError(f"{name}: nativeInput must be a captured JSON object")
        if soft and recorded is not None and not step.get("lockFrame") and (raw is None or raw.get("AutoTargeting")):
            preferred = recorded
            if "window" not in step:
                lo = max(0,recorded-12)
            recorded = None
        if raw is not None and target is not None:
            raise ValueError(f"{name}: specify nativeInput or target")
        for item in targets + ([target] if target is not None else []):
            validate_target(item, roster, name)
        if isinstance(raw, dict) and not raw.get("AutoTargeting") and recorded is None:
            raise ValueError(f"{name}: captured non-auto input needs its recorded frame")
        normalized.append({"id": name, "characterId": actor, "atFrame": recorded,
                           "window": [lo, hi], "target": target, "nativeInput": raw,
                           "preferredFrame":preferred,
                           "lockFrame":bool(step.get("lockFrame")),
                           "targetCandidates": targets,
                           "evidence": step.get("evidence", [])})
    aliases = doc.get("names", {})
    if not isinstance(aliases, dict) or not all(isinstance(x, str) and x for x in aliases.values()):
        raise ValueError("names must map IDs or observed names to display names")
    result = {"format": "ba-axis-draft-v1", "scenario": scene_id, "roster": roster,
            "names": {**NAMES, **aliases}, "steps": normalized,
            "ordered":bool(doc.get("ordered")), "source":doc.get("source")}
    if "startingHand" in doc:
        result["startingHand"] = starting_hand(doc["startingHand"], roster)
    return result


def validate_target(value, roster, name):
    if value == "auto":
        return
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError(f"{name}: target must be auto or a single native selector")
    key, data = next(iter(value.items()))
    valid = ((key in ("self", "boss") and data is True) or
             (key == "characterId" and str(data) in roster) or
             (key == "entityName" and isinstance(data, str) and bool(data)) or
             (key == "world" and isinstance(data, dict) and set(data) == {"x", "y", "z"}
              and all(type(v) in (int, float) and math.isfinite(v) for v in data.values())))
    if not valid:
        raise ValueError(f"{name}: unsupported or unknown target selector")


def auto_input():
    zero = {"x": 0, "y": 0, "z": 0}
    return {"InputPosition": zero, "GuidePosition": zero, "GuideDirection": zero,
            "AutoTargeting": True, "IsAutoUse": False, "IsIgnoreCoolTime": False,
            "IsEmpty": False, "SelectTargets": None}


def make_plan(draft, stage_id, rng, extra, duration, keep_hints=False):
    plan = []
    ordered = draft.get("ordered")
    latest_start = [x["atFrame"] if x["atFrame"] is not None else max(x['window'][0], x['window'][1]-1)
                    for x in draft["steps"]]
    if ordered:
        for i in range(len(latest_start)-2,-1,-1):
            latest_start[i] = min(latest_start[i],latest_start[i+1])
    editable = [i for i, x in enumerate(draft["steps"]) if x["atFrame"] is None and x["preferredFrame"] is not None]
    edit_index = rng.choice(editable) if editable and not keep_hints else None
    for i,row in enumerate(draft["steps"]):
        lo, hi = row["window"]
        actor = row["characterId"] or rng.choice(draft["roster"])
        recorded = row["atFrame"]
        lower = max(lo,plan[-1]["atFrame"]) if ordered and plan else lo
        upper = latest_start[i] if ordered else max(lo,hi-1)
        if upper < lower or (recorded is not None and recorded < lower):
            raise ValueError(f"{row['id']}: timing windows cannot preserve video order; review neighboring events")
        preferred = row["preferredFrame"]
        if recorded is not None:
            start = recorded
        elif preferred is not None and i != edit_index:
            start = min(upper,max(lower,preferred))
        else:
            start = rng.randint(lower,upper)
        target = row["target"]
        if target is None and row["targetCandidates"]:
            target = rng.choice(row["targetCandidates"])
        native = row["nativeInput"]
        step = {"id": row["id"], "atFrame": start, "latestFrame": hi,
                "card": {"characterId": actor}}
        if row["evidence"]:
            step["evidence"] = row["evidence"]
        if native is not None:
            step["nativeInput"] = native
            if native.get("AutoTargeting") and recorded is None:
                step["inputTiming"] = "window"
        elif target is None or target == "auto":
            step.update(nativeInput=auto_input(), inputTiming="window")
        else:
            step["target"] = target
        if row["lockFrame"]:
            step["inputTiming"] = "recorded"
            step["lockFrame"] = True
        plan.append(step)
    for index in range(extra):
        start = rng.randrange(max(1, duration-30))
        plan.append({"id": f"generated-{index+1:03}", "atFrame": start,
                     "latestFrame": min(start+30, duration), "inputTiming": "window",
                     "card": {"characterId": rng.choice(draft["roster"])}, "nativeInput": auto_input()})
    if len({x["id"] for x in plan}) != len(plan):
        raise ValueError("Auto-generated action ID conflicts with an input step")
    plan.sort(key=lambda x: x["atFrame"])
    result = {"schemaVersion": 1, "axisCli": 1, "requireWin": False,
              "stageId": str(stage_id), "steps": plan}
    if "startingHand" in draft:
        result["startingHand"] = draft["startingHand"]
    return result


def perturb(plan, delay):
    steps = []
    for original in plan["steps"]:
        step = dict(original)
        step["atFrame"] += delay
        steps.append(step)
    return {**plan, "steps": steps}


def read_lines(path):
    return [json.loads(row) for row in path.read_text(encoding="utf-8-sig").splitlines()] if path.is_file() else []


def read_starting_hand(checkpoints, first_input):
    for index, observation in enumerate(checkpoints):
        frame = int(observation["battle"]["CurrentFrame"])
        if frame > first_input or (index and frame == first_input):
            break
        hand = [str((slot.get("card") or {}).get("CharacterId") or "")
                for slot in observation.get("cards", {}).get("hand", [])]
        if hand and all(hand):
            return {"frame": frame, "characterIds": hand}
    return None


def target_labels(plan_step, submitted, names):
    selector = plan_step.get("target") or {}
    reports = (submitted.get("nativeInput") or {}).get("SelectTargets") or []
    selected_id = str(selector.get("characterId") or
                      (plan_step["card"]["characterId"] if selector.get("self") else ""))
    labels = [{"name": names.get(selected_id, names.get(x["Name"], x["Name"])),
               "entityId": x.get("EntityId"), "nativeName": x["Name"]} for x in reports]
    if labels:
        return {"mode": "explicit", "targets": labels}
    point = submitted.get("resolvedWorld") or selector.get("world")
    if point:
        return {"mode": "world", "world": point, "targets": []}
    if not submitted:
        return {"mode": "unobserved", "targets": []}
    return {"mode": "automatic", "targets": []}


class Native:
    def __init__(self, pack, row, workspace, sample_every=None, carry=None):
        self.pack, self.row, self.workspace = pack, row, workspace
        self.sample_every = sample_every
        self.carry = carry
        self.python = pack / "python/python.exe"
        if os.name != "nt" or not self.python.is_file():
            raise ValueError("Native runs require Windows x64 and the extracted pack's python/python.exe")
        spec = importlib.util.spec_from_file_location("offline_launch", pack / "launch.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        workspace.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=workspace, prefix="data-")
        self.scene = Path(self.temp.name)
        self.runtime = module.materialize(row, self.scene)

    def close(self):
        self.temp.cleanup()

    def evaluate(self, plan, seed, delay, names, stop_frame=None):
        attempted = perturb(plan, delay)
        expected_hand = plan.get("startingHand")
        objective = "raid-progress" if self.row["mode"] == "raid" else "win-frames"
        for step in attempted["steps"]:
            if step["atFrame"] > step["latestFrame"]:
                return {"seed": seed, "delay": delay, "valid": False, "clear": False,
                        "fitness": None, "casts": [],
                        "failure": {"step": step["id"], "type": "injected_delay_missed_window"},
                        "nativeCalls": 0, "objective": objective}
        with tempfile.TemporaryDirectory(dir=self.workspace, prefix="trial-") as directory:
            directory = Path(directory)
            output = directory / "result"
            axis_path = directory / "plan.json"
            save(axis_path, attempted)
            cmd = [str(self.python), "-B", "-X", "utf8", str(HOST / "run-battle.py"),
                   "--game", str(self.runtime), "--data-dir", str(self.scene / "data"),
                   "--fixture", str(self.scene / "scenario/fixture.json"), "--plan", str(axis_path),
                   "--seed", str(seed), "--checkpoint-frames", str(self.sample_every or (30 if expected_hand else 600)),
                   "--engine", "native-batch",
                   "--release-observation-roots", "--release-battle-roots",
                   "--timeout-seconds", "180", "--output", str(output)]
            if objective == "raid-progress":
                cmd.append("--boss-state")
                if stop_frame is None:
                    cmd.append("--raid-settlement")
            if self.carry:
                carry_path = directory / "previous-settlement.json"
                save(carry_path, self.carry)
                cmd.extend(["--raid-carry", str(carry_path)])
            if stop_frame is not None:
                cmd.extend(["--stop-at-frame",str(stop_frame),"--buffs","--internals"])
            if self.row["runtime_settings"].get("ground_visual_directions"):
                cmd.append("--ground-visual-directions")
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=210)
            report = read(output / "report.json") if (output / "report.json").is_file() else {}
            accepted = report.get("casts") or read_lines(output / "accepted.jsonl")
            inputs = report.get("inputs") or read_lines(output / "inputs.jsonl")
            steps = attempted["steps"]
            casts = []
            for index, entry in enumerate(accepted):
                row = steps[entry["step"]]
                actor = str(row["card"]["characterId"])
                submitted = inputs[index] if len(inputs) > index else {}
                casts.append({"step": row["id"], "actor": names.get(actor, actor), "characterId": actor,
                              "inputFrame": entry["inputFrame"], "acceptedFrame": int(entry["actual"]["frame"]),
                              **target_labels(row, submitted, names)})
            valid = bool(report.get("completed")) and len(accepted) == len(steps) and not proc.returncode
            failure = None
            if proc.returncode:
                log = output / "stderr.log"
                errors = (log.read_text(encoding="utf-8", errors="replace") if log.is_file() else "") + proc.stderr
                failure_text = next((m for m in INPUT_FAILURES if m in errors), None)
                if failure_text is None:
                    raise RuntimeError(f"Native backend failure ({proc.returncode}): {errors[-1500:]}")
                missed = steps[len(accepted)] if len(accepted) < len(steps) else {}
                failure = {"type": "input_divergence", "step": missed.get("id"), "reason": failure_text,
                           "plannedFrame": missed.get("atFrame"), "deadline": missed.get("latestFrame"),
                           "submittedFrame": inputs[len(accepted)]["atFrame"] if len(inputs)>len(accepted) else None}
            final = report.get("final")
            if stop_frame is not None:
                return {"seed":seed,"frame":stop_frame,"reached":report.get("stopped_at_frame")==stop_frame,
                        "casts":casts,"failure":failure,"observation":final,"nativeCalls":1,
                        "updates":report.get("updates")}
            checkpoints = read_lines(output / "checkpoints.jsonl") if self.sample_every or expected_hand else []
            first_input = min((s["atFrame"] for s in steps), default=math.inf)
            observed_hand = read_starting_hand(checkpoints, first_input)
            if expected_hand and (observed_hand or {}).get("characterIds", [])[:len(expected_hand)] != expected_hand:
                valid = False
                failure = {"type": "starting_hand_unconfirmed", "expected": expected_hand,
                           "observed": observed_hand, "firstInputFrame": None if not steps else first_input}
            fitness, clear, progress = None, False, None
            if valid:
                fitness, clear, progress = score_native_result(final, valid, objective, final.get("boss"))
            result = {"seed": seed, "delay": delay, "valid": valid, "clear": clear, "fitness": fitness,
                      "objective": objective, "raidProgress": progress, "casts": casts,
                      "failure": failure, "nativeCalls": 1,
                      "updates": report.get("updates"), "end": (final or {}).get("summary")}
            for key in ("raidSettlement", "raidCarry"):
                if key in report:
                    result[key] = report[key]
            if observed_hand is not None or expected_hand:
                result["startingHand"] = observed_hand
            if self.sample_every and self.row["mode"] == "raid":
                trace = {}
                for observation in checkpoints:
                    bosses = (observation.get("boss") or {}).get("entities", [])
                    if len(bosses) == 1 and bosses[0]["Alive"]:
                        boss = bosses[0]
                        frame = observation["battle"]["CurrentGameTimeFrame"]
                        trace[frame] = {"frame": frame, "boss": boss["Name"], "hp": int(boss["HitPoint"])}
                result["bossTrace"] = list(trace.values())
            return result


def rank(results):
    scores = [x["fitness"] for x in results if x["fitness"] is not None]
    return (sum(x["valid"] for x in results), sum(x["clear"] for x in results),
            min(scores) if scores else -1, statistics.median(scores) if scores else -1)


def summarize(results):
    return {"trials": len(results), "valid": sum(x["valid"] for x in results),
            "clears": sum(x["clear"] for x in results), "nativeCalls": sum(x["nativeCalls"] for x in results),
            "worstFitness": min((x["fitness"] for x in results if x["fitness"] is not None), default=None),
            "objective": results[0]["objective"]}


def run_trials(native, plan, seeds, delays, names):
    return [native.evaluate(plan, seed, delay, names) for seed, delay in itertools.product(seeds, delays)]


def search(args, native, draft, row, duration):
    out = args.output
    names = draft["names"]
    seeds = args.seeds
    holdout = args.holdout
    if not holdout or len(set(seeds)) != len(seeds) or len(set(holdout)) != len(holdout) or set(seeds) & set(holdout):
        raise ValueError("Provide distinct training and holdout seeds")
    settings = {"version": VERSION, "draft": digest(draft), "fixture": row["files"]["scenario/fixture.json"],
                "scene_inputs": digest(row["files"]), "engine": hashlib.sha256((HOST/"run-battle.py").read_bytes()).hexdigest(),
                "cli": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "seeds": seeds, "holdout": holdout,
                "seed": args.search_seed, "delays": args.delays, "max_extra": args.max_extra,
                "requireClear": args.require_clear}
    state_path = out / "search-state.json"
    if args.resume:
        state = read(state_path)
        if state["settings"] != settings:
            raise ValueError("Search settings or inputs changed; use a new output directory")
        if args.budget < state["issued"]:
            raise ValueError("Budget is below the completed evaluation count")
        if state.get("validated") and args.budget > state["issued"]:
            raise ValueError("Holdout results are already released; extend a fresh search with a fresh holdout suite")
    else:
        state = {"settings":settings, "issued":0, "lastIndex":0, "scores":{}, "best":None,
                 "validated":False}
        save(state_path, state)
    width = len(seeds)*len(args.delays)
    if args.budget < width:
        raise ValueError(f"Budget must allow one complete group ({width} trials)")
    while state["issued"] + width <= args.budget and state["lastIndex"] < max(128, 64*args.budget):
        index = state["lastIndex"]
        state["lastIndex"] += 1
        rng = random.Random(f"{args.search_seed}:{index}")
        minimum = 1 if not draft["steps"] else 0
        max_extra = int_range(args.max_extra, minimum, 256-len(draft["steps"]), "max-extra")
        extra = minimum if index == 0 else rng.randint(minimum, max_extra)
        plan = make_plan(draft, row["stageId"], rng, extra, duration, keep_hints=index==0)
        key = digest(plan)
        if key in state["scores"]:
            continue
        results = run_trials(native, plan, seeds, args.delays, names)
        state["issued"] += width
        state["scores"][key] = list(rank(results))
        if state["best"] is None or rank(results) > tuple(state["best"]["rank"]):
            state["best"] = {"plan":plan, "rank":rank(results), "results":results}
        save(state_path, state)
        print(json.dumps({"evaluationTrials":state["issued"],"best":summarize(state["best"]["results"])}),
              file=sys.stderr, flush=True)
    if state["best"] is None:
        raise ValueError("No candidates evaluated")
    if state.get("validated"):
        return read(out/"verification.json")
    plan = state["best"]["plan"]
    save(out / "axis.json", axis_output(plan))
    if args.defer_holdout:
        return {"status":"searching", "axis":str(out/"axis.json"), "issued":state["issued"],
                "training":summarize(state["best"]["results"])}
    results = run_trials(native, plan, holdout, args.delays, names)
    verdict = verify_report(plan, results, names, args.require_clear)
    verdict["training"] = summarize(state["best"]["results"])
    verdict["trainingEvidence"] = state["best"]["results"]
    verdict["evaluationTrials"] = state["issued"]
    save_evidence(out, verdict)
    state["validated"] = True
    save(state_path, state)
    return verdict


def verify_report(plan, results, names, require_clear):
    summary = summarize(results)
    passes = summary["valid"] == summary["trials"] and (not require_clear or summary["clears"] == summary["trials"])
    deliveries = []
    for s in plan["steps"]:
        actor = str(s["card"]["characterId"])
        actual = [cast for x in results for cast in x["casts"] if cast["step"] == s["id"]]
        targets = {t["name"] for a in actual for t in a["targets"]}
        selector = s.get("target") or {}
        declared = selector.get("characterId") or selector.get("entityName") or (actor if selector.get("self") else None)
        deliveries.append({"id":s["id"], "actor":names.get(actor, actor), "atFrame":s["atFrame"],
                           "latestFrame":s["latestFrame"], "targetNames":sorted(targets),
                           "declaredTarget":names.get(str(declared), declared) if declared else ("Boss" if selector.get("boss") else None),
                           "targetStatus":("observed" if targets else
                                           actual[0]["mode"] if actual else "unobserved"),
                           "acceptedFrames":sorted({a["acceptedFrame"] for a in actual})})
    return {"format":"ba-axis-evidence-v1", "axisSha256":axis_digest(plan), "status":"passed" if passes else "failed",
            "requireClear":require_clear, "summary":summary, "actions":deliveries, "trials":results}


def previous_settlement(document, row, roster):
    if (document.get("format") != "ba-axis-evidence-v1" or document.get("status") != "passed"
            or document.get("raidStage") != str(row["stageId"]) or row["mode"] != "raid"):
        raise ValueError("Previous verification must be a matched, valid raid stage")
    previous = set(document.get("raidRoster") or [])
    if not previous or previous == set(roster):
        raise ValueError("The next team needs a separate formation fixture")
    trials = document.get("trials", [])
    if (len(trials) != 1 or trials[0].get("valid") is not True or trials[0].get("clear")
            or not isinstance(trials[0].get("raidSettlement"), dict)):
        raise ValueError("Carry requires one valid, unfinished first-team result with a native settlement")
    return trials[0]["raidSettlement"]


def save_evidence(output, result):
    save(output / "verification.json", result)
    lines = ["# 打轴脚本", "", f"仿真验证结果 `{result['status']}`。", "",
             "| 动作 | 释放者 | 首选提交帧 | 最晚接受帧 | 释放对象 | 实测提交帧 | 实测接受帧 |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    submitted = {}
    for trial in result["trials"]:
        for cast in trial["casts"]:
            submitted.setdefault(cast["step"], set()).add(cast["inputFrame"])
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    for a in result["actions"]:
        target = "、".join(a["targetNames"])
        if not target:
            if a["declaredTarget"]:
                target = str(a["declaredTarget"]) + "（计划，待确认）"
            else:
                target = {"automatic":"自动选目标，实际对象未观测", "world":"指定场地点位"}.get(a["targetStatus"], "待确认")
        if a["targetNames"] and a["declaredTarget"] and str(a["declaredTarget"]) not in a["targetNames"]:
            target += f"（计划为 {a['declaredTarget']}）"
        row = [a["id"], a["actor"], a["atFrame"], a["latestFrame"], target,
               "、".join(map(str, sorted(submitted.get(a["id"], ())))) or "未确认",
               "、".join(map(str, a["acceptedFrames"])) or "未确认"]
        lines.append("| " + " | ".join(map(cell, row)) + " |")
    lines.extend(["", "## 首个失败动作", ""])
    for t in result["trials"]:
        if t["failure"]:
            why = t["failure"]
            lines.append(f"- 种子 {t['seed']}，延迟 {t['delay']} 帧，动作 {why.get('step') or '待确认'}。{why.get('reason', why['type'])}")
    if lines[-1] == "":
        lines.append("本次验证覆盖的试跑均完成输入验收。")
    (output / "axis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def compare_reports(left, right):
    left_by_case = {(t["seed"],t["delay"]):t for t in left["trials"]}
    right_by_case = {(t["seed"],t["delay"]):t for t in right["trials"]}
    rows = []
    for seed, delay in sorted(left_by_case.keys() & right_by_case.keys()):
        before, after = left_by_case[seed,delay], right_by_case[seed,delay]
        def signature(cast):
            if cast is None:
                return None
            return (cast["characterId"], cast["inputFrame"], cast["acceptedFrame"], cast["mode"],
                    cast["targets"],cast.get("world"))
        first = next(((a,b) for a,b in itertools.zip_longest(before["casts"], after["casts"])
                      if signature(a) != signature(b)), None)
        hp_left = {sample["frame"]: sample for sample in before.get("bossTrace", [])}
        hp_right = {sample["frame"]: sample for sample in after.get("bossTrace", [])}
        hp_diff = next(((hp_left[f], hp_right[f]) for f in sorted(hp_left.keys() & hp_right.keys())
                        if hp_left[f] != hp_right[f]), None)
        rows.append({"seed":seed,"delay":delay,"firstCastDifference":first,"firstBossHpDifference":hp_diff,
                     "leftFailure":before["failure"],"rightFailure":after["failure"],
                     "leftRaidProgress":before.get("raidProgress"),"rightRaidProgress":after.get("raidProgress")})
    return {"sameSeedPairs":rows, "unpairedLeft":sorted(left_by_case.keys()-right_by_case.keys()),
            "unpairedRight":sorted(right_by_case.keys()-left_by_case.keys())}


def exact_plan(document,draft,row,duration):
    if any(x["characterId"] is None or x["atFrame"] is None for x in draft["steps"]):
        raise ValueError("Complete draft actions with tune first")
    if document.get("axisCli")==1:
        return {**document, "startingHand": draft["startingHand"]} if "startingHand" in draft else document
    return make_plan(draft,row["stageId"],random.Random(0),0,duration)


def replay_boundary(args,native,row,draft,document,duration):
    plan = exact_plan(document,draft,row,duration)
    frame = int_range(args.frame,0,duration,"replay boundary")
    prefix = [x for x in plan['steps'] if x['atFrame'] < frame]
    if any(x['latestFrame'] > frame for x in prefix):
        raise ValueError("Choose a boundary after the pending input windows have ended")
    prefix_plan = {**plan,"steps":prefix}
    point = native.evaluate(prefix_plan,args.seed,0,draft['names'],stop_frame=frame)
    if not point['reached']:
        raise ValueError(f"Replay did not reach boundary: {point['failure'] or 'battle ended first'}")
    result = {"format":"ba-axis-replay-boundary-v1","scenario":row['id'],"inputsSha256":digest(row['files']),
              "method":"prefix-replay","frame":frame,"seed":args.seed,"prefix":prefix_plan,
              "observed":point}
    save(args.output/"breakpoint.json",result)
    return result


def replay_branch(args,native,row,draft,document,duration):
    point = read(args.breakpoint)
    if (point.get('format') != 'ba-axis-replay-boundary-v1' or point['scenario'] != row['id'] or
            point['inputsSha256'] != digest(row['files'])):
        raise ValueError("Battle fixture or dependency set differs from the replay boundary")
    tail = exact_plan(document,draft,row,duration)['steps']
    if any(x['atFrame'] < point['frame'] for x in tail):
        raise ValueError("Tail actions must start at or after the replay boundary")
    prefix_steps = point['prefix']['steps']
    ids = {x.get('id') for x in prefix_steps}
    if ids & {x.get('id') for x in tail}:
        tail = [{**s,'id':'tail-'+s['id']} for s in tail]
    plan = {k: v for k, v in point['prefix'].items() if k != "restart"}
    plan['steps'] = prefix_steps + tail
    result = verify_report(plan,[native.evaluate(plan,point['seed'],0,draft['names'])],draft['names'],False)
    result['branch'] = {'method':'prefix-replay','frame':point['frame'],'seed':point['seed']}
    save(args.output/"axis.json",axis_output(plan))
    save_evidence(args.output,result)
    return result


def review_video_draft(video, review, actors, duration):
    edits, opening = review_edits(review, video, video, axis_digest(video))
    if opening is not None:
        video["startingHand"] = starting_hand(opening["characterIds"], actors)
        video["source"]["startingHandReview"] = opening
    for step in video["steps"]:
        if step["id"] not in edits:
            continue
        edit, _ = edits[step["id"]]
        if edit.get("alignAcceptedFrame"):
            raise ValueError("Acceptance alignment needs a measured baseline from retest-video")
        for key in ("characterId", "target"):
            if key in edit:
                step[key] = edit[key]
        if "atFrame" in edit:
            begin = int_range(edit["atFrame"], 0, duration - 1, "reviewed input frame")
            end = edit.get("latestFrame", min(begin + 30, duration))
            int_range(end, begin + 1, duration, "reviewed acceptance deadline")
            step.update(atFrame=begin, window=[begin, end], preferredFrame=begin, lockFrame=True)
        elif "latestFrame" in edit:
            raise ValueError("A draft acceptance deadline needs a reviewed input frame")
        step["evidence"].append({"source": "reviewed-video", "frame": edit["videoFrame"], "review": edit["reason"]})
    normalize(video, video["scenario"], actors, duration)
    return video


def retest_from_video(args, pack, row, actors, duration):
    document = read(args.axis)
    draft = normalize(document, args.scene, actors, duration)
    plan = exact_plan(document, draft, row, duration)
    review = read(args.review)
    video = import_video(args, actors, duration, draft["names"],
                         allow_empty=isinstance(review, dict) and review.get("startingHand") and not review.get("edits"))
    edits, opening = review_edits(review, video, plan, axis_digest(plan))
    expected_hand = starting_hand(opening["characterIds"], actors) if opening is not None else None
    for step, (edit, _) in edits.items():
        if "target" in edit:
            validate_target(edit["target"], actors, step)
        if "characterId" in edit and str(edit["characterId"]) not in actors:
            raise ValueError(f"{step}: reviewed actor is outside the captured roster")
    carry = previous_settlement(read(args.carry_from), row, actors) if args.carry_from else None
    stride = int_range(args.sample_every, 1, duration, "sample-every")
    output = args.output.resolve()
    output.mkdir(parents=True)
    native = Native(pack, row, output, stride, carry)
    require_clear = args.require_clear or carry is not None
    try:
        before = native.evaluate(plan, args.seed, 0, video["names"])
        baseline = verify_report(plan, [before], video["names"], require_clear)
        if row["mode"] == "raid":
            baseline.update(raidStage=str(row["stageId"]), raidRoster=actors)
            if carry:
                baseline["previousRaidSettlement"] = carry
        (output / "before").mkdir()
        save(output / "before" / "axis.json", axis_output(plan))
        save_evidence(output / "before", baseline)
        revised, changes = revised_plan(plan, edits, before, duration, auto_input)
        if expected_hand is not None:
            revised["startingHand"] = expected_hand
        normalize(revised, args.scene, actors, duration)
        revised = axis_output(revised)
        save(output / "axis.json", revised)
        after = native.evaluate(revised, args.seed, 0, video["names"])
        result = verify_report(revised, [after], video["names"], require_clear)
        if row["mode"] == "raid":
            result.update(raidStage=str(row["stageId"]), raidRoster=actors)
            if carry:
                result["previousRaidSettlement"] = carry
        save_evidence(output, result)
    finally:
        native.close()
    checks = review_comparison(changes, before, after, args.frame_slack)
    aligned = all(c.get("alignmentVerified", True) for c in checks)
    answer = {"format": "ba-axis-video-retest-v1", "status": result["status"] if aligned else "failed",
              "scenario": args.scene, "seed": args.seed, "delay": 0, "video": video["source"],
              "parentAxisSha256": baseline["axisSha256"], "axisSha256": result["axisSha256"],
              "frameSlack": args.frame_slack, "changes": checks,
              "nativeComparison": compare_reports(baseline, result),
              "before": {k: before[k] for k in ("valid", "clear", "fitness", "end")},
              "after": {k: after[k] for k in ("valid", "clear", "fitness", "end")}}
    if opening is not None:
        answer["startingHand"] = {"videoEvidence": opening, "before": before.get("startingHand"),
                                  "after": after.get("startingHand")}
    save(output / "video-retest.json", answer)
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("doctor")
    comp = commands.add_parser("compare")
    comp.add_argument("left",type=Path)
    comp.add_argument("right",type=Path)
    retest = commands.add_parser("retest-video", help="Apply verified video edits and run matched native A/B replays")
    retest.add_argument("--scene", required=True)
    retest.add_argument("--axis", type=Path, required=True)
    retest.add_argument("--review", type=Path, required=True)
    retest.add_argument("--seed", type=int, required=True)
    retest.add_argument("--output", type=Path, required=True)
    retest.add_argument("--sample-every", type=int, default=30)
    retest.add_argument("--frame-slack", type=int, choices=range(31), default=2,
                        metavar="FRAMES", help="Maximum accepted-frame error for requested clock alignment (0–30)")
    retest.add_argument("--carry-from", type=Path)
    retest.add_argument("--require-clear", action="store_true")
    add_video_arguments(retest)
    rules = commands.add_parser("restart-rules", help="Fit a Boss HP checkpoint and test it on held-out matching axes")
    rules.add_argument("fit", type=Path)
    rules.add_argument("holdout", type=Path)
    rules.add_argument("--window", type=int, nargs=2, metavar=("FIRST", "LAST"))
    rules.add_argument("--min-fitness", type=float, required=True)
    rules.add_argument("--margin", type=int, required=True)
    rules.add_argument("--metric", choices=("both", "hp-bars", "hp"), default="both")
    rules.add_argument("--hp-margin", type=int, default=0)
    rules.add_argument("--axis", type=Path, help="Attach the calibrated rule to this exact generated axis")
    rules.add_argument("--confirm-samples", type=int, default=3)
    rules.add_argument("--min-confidence", type=float, default=.95)
    rules.add_argument("--output", type=Path, required=True)
    for name in ("init", "init-video", "tune", "verify", "show", "break", "branch"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--scene", required=True)
        if name == "show":
            continue
        if name == "init-video":
            cmd.add_argument("--output", required=True, type=Path)
            cmd.add_argument("--review", type=Path, help="Apply manually verified starting hand and action observations")
            add_video_arguments(cmd)
            continue
        cmd.add_argument("--input", type=Path)
        cmd.add_argument("--output", required=True, type=Path)
        if name == "break":
            cmd.add_argument("--frame", type=int, required=True)
            cmd.add_argument("--seed", type=int, required=True)
            continue
        if name == "branch":
            cmd.add_argument("--breakpoint", type=Path, required=True)
            continue
        if name != "init":
            cmd.add_argument("--seeds", required=True, type=int, nargs="+")
            cmd.add_argument("--delays", type=int, nargs="+", default=[0, 2, 5])
            cmd.add_argument("--require-clear", action="store_true")
        if name == "verify":
            cmd.add_argument("--sample-every", type=int, help="Record boss HP at this logic update interval")
            cmd.add_argument("--carry-from", type=Path, help="First team's verification.json for single-boss continuation")
        if name == "tune":
            cmd.add_argument("--holdout", required=True, type=int, nargs="+")
            cmd.add_argument("--budget", type=int, required=True, help="Training seed/timing pairs")
            cmd.add_argument("--search-seed", type=int, default=1)
            cmd.add_argument("--max-extra", type=int, default=3)
            cmd.add_argument("--resume", action="store_true")
            cmd.add_argument("--defer-holdout", action="store_true")
    args = parser.parse_args()
    if args.command == "compare":
        print(json.dumps(compare_reports(read(args.left),read(args.right)),ensure_ascii=False))
        return 0
    if args.command == "restart-rules":
        if args.output.exists():
            raise ValueError("Output already exists")
        answer = calibrate_rule(read(args.fit), read(args.holdout), args.window, args.min_fitness,
                                args.margin, args.confirm_samples, args.min_confidence, args.metric, args.hp_margin)
        if args.axis:
            axis = read(args.axis)
            checksum = axis_digest(axis)
            if axis.get("inputBackend") == "Windows.SendInput":
                checksum = hashlib.sha256(args.axis.read_bytes()).hexdigest()
            if checksum != answer["axisSha256"]:
                raise ValueError("The attached restart rule must match the measured axis")
            save(args.output, {**axis, "restart": answer})
        else:
            save(args.output, answer)
        print(json.dumps(answer, ensure_ascii=False))
        return 0 if answer["rules"] else 2
    if args.pack is None:
        parser.error("--pack is required")
    pack = args.pack.resolve()
    if args.command in ("list","doctor"):
        rows = load_pack(pack, None)
        answer = ([{k:r[k] for k in ("id","mode","group","difficulty","stageId")} for r in rows.values()]
                  if args.command == "list" else
                  {"protocol":VERSION,"scenes":len(rows),"runtime":"Windows x64",
                   "nativeAvailable":os.name=="nt" and (pack/"python/python.exe").is_file(),
                   "partialAxis":True,"searchResume":True,"replayBreakpoint":True,
                   "raidContinuation":"single-boss-event",
                   "nativeSnapshotRestore":False,"liveCommands":False})
    else:
        row, actors, duration, reference = load_pack(pack, args.scene)
        if args.command == "show":
            answer = {k:row[k] for k in ("id","mode","group","stageId","difficulty","seed")}
            answer.update(roster=actors, durationFrames=duration)
            print(json.dumps(answer,ensure_ascii=False))
            return 0
        if not actors:
            raise ValueError("Scenario roster is unavailable")
        if args.command == "retest-video":
            answer = retest_from_video(args, pack, row, actors, duration)
            print(json.dumps(answer, ensure_ascii=False))
            return 2 if answer["status"] == "failed" else 0
        if args.command == "init-video":
            document = import_video(args,actors,duration,NAMES)
            if args.review:
                document = review_video_draft(document, read(args.review), actors, duration)
        else:
            document = read(args.input) if args.input else ({"steps":[]} if args.command=="tune" else reference)
        draft = normalize(document,args.scene,actors,duration,soft=args.command in ("init","tune"))
        if args.command in ("init","init-video"):
            if args.output.exists():
                raise ValueError("Output already exists")
            save(args.output,draft)
            answer = draft
        else:
            delays=getattr(args,'delays',[])
            if any(delay < 0 for delay in delays) or len(set(delays)) != len(delays):
                raise ValueError("Timing delays must be distinct nonnegative frame counts")
            sample_every = getattr(args, "sample_every", None)
            if sample_every is not None:
                int_range(sample_every, 1, duration, "sample-every")
            carry_path = getattr(args, "carry_from", None)
            carry = previous_settlement(read(carry_path), row, actors) if carry_path else None
            args.output = args.output.resolve()
            args.output.mkdir(parents=True, exist_ok=bool(getattr(args,"resume",False)))
            native = Native(pack,row,args.output,sample_every,carry)
            try:
                if args.command == "tune":
                    answer = search(args,native,draft,row,duration)
                elif args.command == "break":
                    answer = replay_boundary(args,native,row,draft,document,duration)
                elif args.command == "branch":
                    answer = replay_branch(args,native,row,draft,document,duration)
                else:
                    plan = exact_plan(document,draft,row,duration)
                    answer = verify_report(plan,run_trials(native,plan,args.seeds,args.delays,draft["names"]),
                                           draft["names"],args.require_clear or carry is not None)
                    if row["mode"] == "raid":
                        answer.update(raidStage=str(row["stageId"]), raidRoster=actors)
                    if carry:
                        answer["previousRaidSettlement"] = carry
                    save_evidence(args.output,answer)
                    save(args.output/"axis.json", axis_output(plan))
            finally:
                native.close()
    print(json.dumps(answer,ensure_ascii=False))
    return 2 if isinstance(answer,dict) and answer.get("status")=="failed" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error":str(exc)},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(1)
