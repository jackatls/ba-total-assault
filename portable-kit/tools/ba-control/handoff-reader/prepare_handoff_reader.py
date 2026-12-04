"""Stage the HUD reader in a fresh checkout of the pinned handoff desktop branch."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess


PIN = "8d272207bdd7741517179fedfbe9164cc34605b2"
ANDROID = "apps/total_assault_video_to_text_android/app/src/main/java/com/jackatls/bavideototext"
WINDOWS = "apps/total_assault_video_to_text_windows/src/main/java/com/jackatls/bavideototext"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path, help="Existing checkout containing the pinned revision")
    parser.add_argument("destination", type=Path, help="New Windows desktop build worktree")
    args = parser.parse_args()
    destination = args.destination.resolve()
    if destination.exists():
        parser.error("Destination already exists")
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
    subprocess.run(["git", "-C", str(args.handoff), "worktree", "add", "--detach", str(destination), PIN],
                   check=True, env=env)
    policy = destination / ANDROID / "OptionalHudPolicy.java"
    text = policy.read_text(encoding="utf-8")
    old = "static final boolean HP_ENABLED = false;"
    if text.count(old) != 1:
        raise ValueError("The pinned source does not expose the expected HP switch")
    policy.write_text(text.replace(old, "static final boolean HP_ENABLED = true;"), encoding="utf-8")
    target = destination / WINDOWS / "AxisHudReader.java"
    with target.open("xb") as file, Path(__file__).with_name("AxisHudReader.java").open("rb") as source:
        shutil.copyfileobj(source, file)
    print(destination / "apps/total_assault_video_to_text_windows")


if __name__ == "__main__":
    main()
