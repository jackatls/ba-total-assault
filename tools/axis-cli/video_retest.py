"""Apply reviewed video evidence to an existing axis and compare native runs."""
from copy import deepcopy
import math


def review_edits(review, video, plan, checksum):
    if not isinstance(review, dict) or not isinstance(review.get("edits", []), list):
        raise ValueError("Review needs an edits array or a starting hand observation")
    opening = review.get("startingHand")
    if opening is None and not review.get("edits"):
        raise ValueError("Review needs at least one verified change")
    if opening is not None:
        if (not isinstance(opening, dict) or set(opening) - {"characterIds", "videoFrame", "videoTimeSeconds", "reason"}
                or not isinstance(opening.get("characterIds"), list)
                or not isinstance(opening.get("reason"), str) or not opening["reason"].strip()):
            raise ValueError("Reviewed starting hand needs characterIds and its source")
        frame, seconds = opening.get("videoFrame"), opening.get("videoTimeSeconds")
        if not (type(frame) is int and frame >= 0 or
                type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0):
            raise ValueError("Reviewed starting hand needs a video frame or time")
    source = video["source"]
    if not any(review.get(k) and review[k] == source.get(k) for k in ("videoId", "resultSha256")):
        raise ValueError("Review must identify this video ID or recognition result SHA-256")
    if any(k in review and review[k] != source.get(k)
           for k in ("videoId", "resultSha256", "segment", "segments")):
        raise ValueError("Review identifies another video result or segment")
    if "axisSha256" in review and review["axisSha256"] != checksum:
        raise ValueError("Review was written for a different axis revision")
    plan_ids = {step["id"] for step in plan["steps"]}
    by_frame = {}
    for observation in video["steps"]:
        by_frame.setdefault(observation["evidence"][0]["frame"], []).append(observation)
    edits = {}
    for edit in review.get("edits", []):
        if not isinstance(edit, dict) or set(edit) - {"step", "videoFrame", "reason", "atFrame",
                "latestFrame", "alignAcceptedFrame", "characterId", "target"}:
            raise ValueError("Unsupported video edit fields")
        step, frame, reason = edit.get("step"), edit.get("videoFrame"), edit.get("reason")
        if not isinstance(step, str) or step not in plan_ids or step in edits:
            raise ValueError("Each video edit needs a unique existing action ID")
        if type(frame) is not int or frame < 0 or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{step}: provide the reviewed video frame and what the footage shows")
        matches = by_frame.get(frame, [])
        if len(matches) != 1:
            raise ValueError(f"{step}: select one observed event at video frame {frame} in this segment")
        retime = edit.get("alignAcceptedFrame", False)
        if type(retime) is not bool or (retime and "atFrame" in edit):
            raise ValueError(f"{step}: choose either an explicit input frame or acceptance alignment")
        if retime and matches[0]["evidence"][0]["clockMethod"] != "clock_anchors":
            raise ValueError(f"{step}: acceptance alignment needs calibrated native clock anchors")
        if not (retime or any(k in edit for k in ("atFrame", "characterId", "target"))):
            raise ValueError(f"{step}: no reviewed action change")
        if "target" in edit and edit["target"] is None:
            raise ValueError(f"{step}: use 'auto' to remove a named target")
        edits[step] = edit, matches[0]
    video_frames = [edits[s["id"]][0]["videoFrame"] for s in plan["steps"] if s["id"] in edits]
    if any(b <= a for a, b in zip(video_frames, video_frames[1:])):
        raise ValueError("Reviewed video events must preserve the axis action order")
    return edits, opening


def revised_plan(plan, edits, baseline, duration, automatic_input):
    observed = {cast["step"]: cast for cast in baseline["casts"]}
    revised = deepcopy({k: v for k, v in plan.items() if k != "restart"})
    changes = []
    for step in revised["steps"]:
        if step["id"] not in edits:
            continue
        edit, observation = edits[step["id"]]
        original = deepcopy(step)
        actor = str(step["card"]["characterId"])
        desired = str(edit.get("characterId", actor))
        if "characterId" not in edit and observation["characterId"] not in (None, desired):
            raise ValueError(f"{step['id']}: the observed actor differs, explicitly confirm the character ID")
        if desired != actor:
            step["card"]["characterId"] = desired
            if "nativeInput" in step and not step["nativeInput"].get("AutoTargeting") and "target" not in edit:
                raise ValueError(f"{step['id']}: replace the old actor's captured target explicitly")
        if "target" in edit:
            step.pop("nativeInput", None)
            if edit["target"] == "auto":
                step.pop("target", None)
                step["nativeInput"] = automatic_input()
            else:
                step["target"] = edit["target"]
        frame = edit.get("atFrame", step["atFrame"])
        if edit.get("alignAcceptedFrame"):
            cast = observed.get(step["id"])
            if not cast or desired != actor or "target" in edit:
                raise ValueError(f"{step['id']}: measure acceptance delay on the same actor and target first")
            frame = observation["preferredFrame"] - (cast["acceptedFrame"] - cast["inputFrame"])
        if edit.get("alignAcceptedFrame") or "atFrame" in edit:
            step.update(atFrame=frame, inputTiming="recorded", lockFrame=True)
        step["latestFrame"] = edit.get("latestFrame", step["latestFrame"])
        if (type(step["atFrame"]) is not int or type(step["latestFrame"]) is not int
                or not 0 <= step["atFrame"] < step["latestFrame"] <= duration):
            raise ValueError(f"{step['id']}: revised timing needs a valid input frame and acceptance deadline")
        if step == original:
            raise ValueError(f"{step['id']}: review did not change the executable action")
        proof = {**observation["evidence"][0], "source": "reviewed-video", "review": edit["reason"]}
        step["evidence"] = [*step.get("evidence", []), proof]
        changes.append({"step": step["id"], "before": original, "after": step, "videoEvidence": proof,
                        "alignAcceptedFrame": edit.get("alignAcceptedFrame", False)})
    frames = [step["atFrame"] for step in revised["steps"]]
    if frames != sorted(frames):
        raise ValueError("A video edit would reorder actions. Review the surrounding casts")
    return revised, changes


def review_comparison(changes, before, after, slack):
    indexed = [{a["step"]: a for a in trial["casts"]} for trial in (before, after)]
    for change in changes:
        evidence = change["videoEvidence"]
        frame = evidence.get("timeHint") if evidence.get("clockMethod") == "clock_anchors" else None
        observed = [run.get(change["step"]) for run in indexed]
        change["observedBefore"], change["observedAfter"] = observed
        if frame is not None:
            change["referenceAcceptanceFrame"] = frame
            change["acceptanceFrameError"] = [None if cast is None else cast["acceptedFrame"] - frame
                                               for cast in observed]
        if change["alignAcceptedFrame"]:
            error = change["acceptanceFrameError"][1]
            change["alignmentVerified"] = error is not None and abs(error) <= slack
    return changes
