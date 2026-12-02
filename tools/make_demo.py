#!/usr/bin/env python3
"""Make a demo event to try Dance Tagger without your own footage.

    tools/make_demo.py DIR          then:  DANCE_TAGGER_VIDEOS=DIR ./dance_tagger.py

DIR gets one dated folder of short generated clips (ffmpeg test patterns, 4 s each), a few tags and
sections already filled in, and a people directory. Every name is made up.
"""
import json
import subprocess
import sys
from pathlib import Path

PEOPLE = ["Nova", "Kid Echo", "Lumen", "Bounce", "Mia Flux", "Tetris", "Rafa Pop", "Juno"]
PATTERNS = ["testsrc2", "smptebars", "rgbtestsrc", "testsrc"]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = Path(sys.argv[1]).expanduser()
    day = root / "26031401"
    (day / "tags").mkdir(parents=True, exist_ok=True)
    stems = []
    for i in range(14):
        stem = f"C20260314_{1400 + i}"
        stems.append(stem)
        out = day / f"{stem}.MP4"
        if not out.exists():
            hue = i * 26
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            f"{PATTERNS[i % 4]}=size=960x540:rate=25:duration=4",
                            "-vf", f"hue=h={hue}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-metadata", f"creation_time=2026-03-14T19:{i:02d}:00Z", str(out)], check=True)
    battles = [(0, ["Nova", "Juno"]), (1, ["Bounce", "Mia Flux"]), (2, ["Kid Echo", "Rafa Pop"]),
               (3, ["Lumen", "Tetris"]), (5, ["Nova", "Mia Flux"]), (6, ["Kid Echo", "Lumen"])]
    for i, people in battles:
        rnd = "top 8" if i < 4 else "semifinals"
        (day / "tags" / f"{stems[i]}.json").write_text(json.dumps({
            "time": f"{rnd} popping", "people": [p.lower() for p in people], "additional": [],
            "time_tags": {"Round": rnd, "Style": "popping"}, "video": f"{stems[i]}.MP4"}, indent=1))
    (day / "tags" / f"{stems[4]}.json").write_text(json.dumps({"time": None, "people": [], "additional": ["misc"],
                                                               "video": f"{stems[4]}.MP4"}))
    (day / "tags" / "_sections.json").write_text(json.dumps({"sections": [
        {"name": "top 8 popping", "tags": {"Round": ["top 8"], "Style": ["popping"]}, "start": stems[0], "end": stems[4], "color": 1},
        {"name": "semifinals popping", "tags": {"Round": ["semifinals"], "Style": ["popping"]}, "start": stems[5], "end": stems[7], "color": 4}]}, indent=1))
    (root / "people.json").write_text(json.dumps({
        "fields": [{"key": "instagram", "label": "Instagram", "type": "text", "options": []},
                   {"key": "other_names", "label": "Other names", "type": "list", "options": []}],
        "people": {p: {"instagram": "@" + p.lower().replace(" ", "")} for p in PEOPLE}}, indent=1, ensure_ascii=False))
    print(f"demo event in {day}")


if __name__ == "__main__":
    main()
