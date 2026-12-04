"""Import observations exported by handoff's Windows desktop recognizer."""
import bisect
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

HANDOFF_REVISION = "8d272207bdd7741517179fedfbe9164cc34605b2"
WINDOWS_MAIN = "com.jackatls.bavideototext.windows.WindowsCli"


def add_arguments(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Desktop recognizer result JSON")
    source.add_argument("--video", type=Path, help="Run the Desktop recognizer on a local video")
    source.add_argument("--bvid", help="Run the Desktop recognizer on a Bilibili BV")
    parser.add_argument("--part", type=int, default=1, help="Bilibili part number, starting at 1")
    parser.add_argument("--java", default="java")
    parser.add_argument("--desktop-jar", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--segment", type=int, action="append",
                        help="Zero-based Desktop battle segment. Repeat for fragments of the same fight.")
    parser.add_argument("--clock", type=Path, help="JSON array of [videoFrame, logicFrame] anchors")
    parser.add_argument("--names", type=Path, help="JSON object mapping native character IDs to display names")
    parser.add_argument("--tolerance", type=int, default=30, help="Search radius around a video-derived frame hint")


def desktop_result(args):
    if args.input:
        return args.input.resolve(strict=True)
    if not args.desktop_jar or not args.models:
        raise ValueError("Running Handoff Desktop requires --desktop-jar and --models")
    if args.bvid:
        if not re.fullmatch(r"BV[0-9A-Za-z]{10}", args.bvid) or args.part < 1:
            raise ValueError("Provide a valid BV ID and one-based part number")
        inputs = [args.bvid, str(args.part)]
    else:
        video = args.video.resolve(strict=True)
        if not video.is_file():
            raise ValueError("Provide a readable local video file")
        inputs = [str(video)]
    jar = args.desktop_jar.resolve(strict=True)
    models = args.models.resolve(strict=True)
    command = [args.java, "-Dfile.encoding=UTF-8", "-Dba.cli.summary=true", "-cp", str(jar),
               WINDOWS_MAIN, *inputs, str(models)]
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800)
    if proc.returncode:
        raise RuntimeError(f"Desktop recognizer failed ({proc.returncode}): {proc.stderr[-1600:]}")
    result = next((x.removeprefix("Result: ").strip() for x in reversed(proc.stdout.splitlines())
                   if x.startswith("Result: ")), None)
    if not result:
        raise RuntimeError("Desktop recognizer did not announce a Result path")
    return Path(result).resolve(strict=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def frame_mapper(anchors, duration):
    pairs = []
    for pair in anchors:
        if (not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair) or
                pair[0] < 0 or not 0 <= pair[1] <= duration):
            raise ValueError("Clock anchors must be [videoFrame, logicFrame] integer pairs")
        if pairs and (pair[0] <= pairs[-1][0] or pair[1] < pairs[-1][1]):
            raise ValueError("Clock anchors must increase in video frame and preserve logic frame order")
        pairs.append(pair)
    def convert(frame):
        i = bisect.bisect_left([v for v, _ in pairs], frame)
        if i < len(pairs) and pairs[i][0] == frame:
            return pairs[i][1]
        if 0 < i < len(pairs):
            x0, y0 = pairs[i-1]
            x1, y1 = pairs[i]
            return round(y0 + (y1-y0)*(frame-x0)/(x1-x0))
        return None
    return convert


def to_draft(data, scene, roster, duration, names, anchors, segment, tolerance, allow_empty=False):
    if not isinstance(data,dict) or not isinstance(data.get("events"),list):
        raise ValueError("Expected a handoff Desktop result with an events array")
    if type(tolerance) is not int or not 1 <= tolerance <= 600:
        raise ValueError("Tolerance must be 1 to 600 logic frames")
    if not isinstance(names,dict) or not all(isinstance(x,str) and x for x in names.values()):
        raise ValueError("Names must map native character IDs to display names")
    events = [e for e in data["events"] if isinstance(e,dict) and type(e.get("frame")) is int]
    if len(events) != len(data["events"]):
        raise ValueError("Each Desktop event must have an integer video frame")
    segments = {x.get("segment_index",0) for x in events}
    selected = [segment] if type(segment) is int else segment or []
    if not selected and len(segments) > 1:
        raise ValueError("Multiple battle segments found; select one with --segment")
    if selected:
        if any(type(x) is not int or x < 0 for x in selected) or sorted(set(selected)) != selected:
            raise ValueError("Select distinct Desktop segments in increasing order")
        if len(selected) > 1 and not set(selected) <= segments:
            raise ValueError("Each selected segment must contain Desktop release observations")
        events = [x for x in events if x.get("segment_index",0) in selected]
    if not events and not allow_empty:
        raise ValueError("Selected segment contains no Desktop release observations")
    mapper = frame_mapper(anchors,duration)
    rows = []
    candidate_times = []
    for e in sorted(events,key=lambda e:e["frame"]):
        video_frame = e["frame"]
        hint = mapper(video_frame)
        method = "clock_anchors" if hint is not None else None
        timer = e.get("battle_time_seconds")
        if hint is None and type(timer) in (int,float) and math.isfinite(timer) and 0<=timer*30<=duration:
            hint,method = round(duration-timer*30), "displayed_countdown"
        raw_id = str(e.get("role_id"))
        shown = e.get("role_name")
        matched = [i for i in roster if names.get(i)==shown and shown]
        recognized = raw_id if raw_id in roster else matched[0] if len(matched)==1 else None
        if recognized and matched and recognized not in matched:
            recognized = None
        readout = e.get("role_readout_evidence") or {}
        if isinstance(readout,dict) and readout.get("resolved") is False:
            recognized = None
        evidence = {k:e[k] for k in ("frame","time_seconds","segment_index","role_id","role_name",
                    "role_score","role_readout_evidence","role_evidence_frame","timer_evidence_frame",
                    "timer_evidence_status","battle_time_seconds",
                    "cost","boss_hp","boss_hp_bars","boss_hp_bars_score","hp_unit","hp_policy",
                    "hp_evidence_frame","hp_evidence_status","hp_evidence_box","role_evidence_box",
                    "redirect_target_id","redirect_target_name","rion_inherited") if k in e}
        evidence.update(source="handoff-desktop", timeHint=hint, clockMethod=method)
        row = {"id":f"video-{len(rows)+1:03}", "characterId":recognized, "preferredFrame":hint,
               "evidence":[evidence]}
        rows.append(row)
        candidate_times.append(hint)
    for i,row in enumerate(rows):
        hint = candidate_times[i]
        if hint is not None:
            lower,upper = max(0,hint-tolerance),min(duration,hint+tolerance)
        else:
            before = next((q for q in reversed(candidate_times[:i]) if q is not None),0)
            after = next((q for q in candidate_times[i+1:] if q is not None),duration)
            lower,upper = max(0,min(before,after)-tolerance),min(duration,max(before,after)+tolerance)
        row["window"] = [lower,upper]
    return {"scenario":scene,"names":names,"ordered":True,"steps":rows}


def import_video(args, roster, duration, base_names, allow_empty=False):
    source = desktop_result(args)
    data = read_json(source)
    names = {**base_names, **(read_json(args.names) if args.names else {})}
    anchors = read_json(args.clock) if args.clock else []
    draft = to_draft(data,args.scene,roster,duration,names,anchors,args.segment,args.tolerance,allow_empty)
    segments = sorted({step["evidence"][0].get("segment_index", 0) for step in draft["steps"]})
    if len(segments) > 1:
        selection = {"segments": segments}
    else:
        fallback = args.segment[0] if isinstance(args.segment, list) else args.segment
        selection = {"segment": segments[0] if segments else fallback}
    draft["source"] = {"kind":"handoff-desktop", "revision":HANDOFF_REVISION,
                       "resultSha256":hashlib.sha256(source.read_bytes()).hexdigest(),
                       "videoId":data.get("video_id"), **selection,
                       "recognizedEvents":len(draft["steps"])}
    return draft
