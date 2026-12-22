"""Small front end for the private, relocatable team package."""

import json
import subprocess
import sys
import zipfile
from datetime import datetime

from roster import HOST, students
from verify_offline_rosters import ARCHIVE_SHA, NAME, heroes, sha

ROOT = HOST.parent


def custom():
    archive = ROOT / ".local/private-release" / (NAME + ".zip")
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("基础包校验失败")
    with zipfile.ZipFile(archive) as z:
        rows = json.loads(z.read(NAME + "/catalog.json"))["scenarios"]
        catalog = {r["id"]: r for r in rows}
        print("场景可查 scenes.txt。直接按回车选盖布拉 TM。")
        scene = input("场景 ID > ").strip() or "raid-geburah-tm-52ex"
        if scene not in catalog:
            raise ValueError("未找到场景")
        blob = catalog[scene]["files"]["scenario/fixture.json"]
        positions = heroes(json.loads(z.read(NAME + "/blobs/" + blob)))
    pool = {hero: (row, name) for hero, row, name, _ in students(ROOT / "bank")}
    print("学生 ID 和名字可查 students.txt。输入整队 ID，用空格分隔，前排在前。")
    positions.sort(key=lambda x: (x["row"], x["slot"]))
    for role, title in [(1, "前排"), (2, "后排")]:
        print(title, *(p["id"] for p in positions if p["row"] == role))
    picks = list(map(int, input("编队 > ").split()))
    if len(picks) != len(positions) or len(set(picks)) != len(picks):
        raise ValueError("人数不符或重复选择学生")
    args = ["--scene", scene]
    for p, h in zip(positions, picks):
        if h not in pool or pool[h][0] != p["row"]:
            raise ValueError(f"学生 {h} 未收录或位置不符")
        if p["id"] != h:
            args.extend(["--replace", str(p["id"]), str(h)])
    if len(args) == 2:
        args.extend(["--replace", str(picks[0]), str(picks[0])])
    opening = input("可选 1 到 3 个首选手牌 ID，留空沿用场景的起手规则 > ").split()
    if opening:
        args.extend(["--opening", *opening])
    plan = input("可拖入出牌计划 JSON，留空不主动放 EX > ").strip().strip('"')
    if plan:
        args.extend(["--plan", plan])
    return args


def main():
    print("离线换队仿真    1 泳装未花直接攻击    2 切换再攻击    3 切换再解除    4 自定义队伍")
    choice = input("选择编号，回车默认 1 > ").strip() or "1"
    if choice == "4":
        args = custom()
    else:
        mode = {"1": "attack", "2": "second", "3": "cancel"}.get(choice)
        if not mode:
            raise ValueError("请输入 1 到 4")
        args = [
            "--scene",
            "raid-8",
            "--replace",
            "10007",
            "10122",
            "--plan",
            str(ROOT / "examples" / f"roster-mika-{mode}.json"),
        ]
    dest = ROOT / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    print("结果目录", dest, flush=True)
    return subprocess.call(
        [
            sys.executable,
            "-B",
            str(HOST / "roster.py"),
            str(ROOT),
            "--bank",
            str(ROOT / "bank"),
            "--output",
            str(dest),
            *args,
        ]
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, EOFError) as exc:
        sys.exit(str(exc))
