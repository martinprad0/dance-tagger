"""Constants and the user's settings (folders, tag categories, playback), in ~/.config/dance_tagger/."""

import json
import os
from pathlib import Path

VIDEOS = Path(os.environ.get("DANCE_TAGGER_VIDEOS") or Path.home() / "Videos" / "ZV-E10")   # dated folders + people.json
TAG_DIR = "tags"
SECTIONS_FILE = "_sections.json"
PEOPLE_FILE = VIDEOS / "people.json"         # the people directory, shared by every event
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mts", ".mkv"}

# (tag, label, icon, shortcut)
FLAGS = [("discarded", "Discarded", "❌", "<Control>d"),
         ("misc", "Misc", "⭐", "<Control>m"),
         ("unwanted", "Unwanted", "🤮", "<Control>u"),
         ("group", "Group", "👥", "<Control>g")]

PALETTE = [(0.95, 0.55, 0.20), (0.30, 0.65, 0.95), (0.55, 0.85, 0.35), (0.90, 0.35, 0.55),
           (0.65, 0.50, 0.95), (0.95, 0.80, 0.25), (0.25, 0.80, 0.75), (0.95, 0.45, 0.35),
           (0.60, 0.75, 0.95), (0.80, 0.60, 0.40)]

SETTINGS_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "dance_tagger" / "settings.json"
DEFAULTS = {
    # the section ("time") tags: categories in order, each with its tags in order
    "categories": [
        {"name": "Round", "multiple": False,
         "tags": ["prelims", "top 32", "top 16", "top 8", "semifinals", "finals", "showcase",
                  "judges demo", "cypher", "exhibition"]},
        {"name": "Style", "multiple": False,
         "tags": ["hiphop", "popping", "openstyle", "breaking", "house", "locking", "waacking", "krump",
                  "vogue", "7 to smoke", "kids"]},
    ],
    "folders": [],             # the folders being worked on (empty: the newest dated folder)
    "extra_folders": [],       # folders added by hand, outside ~/Videos/ZV-E10
    "mode": "frames",          # "frames": short silent jumps through the clip; "full": play it
    "start": "beginning",      # full video starts at: "beginning", "middle", "random"
    "jumps": 8,
    "jump_s": 1.5,
    "muted": False,            # full video only; frames are always silent
    "gap_min": 4,              # pauses this long are shaded on the timeline
    "filter_people": False,    # "Filter autocomplete": suggest only people of the same section/tag
    "filter_by": "",           # "" = same section name, or a category name = same tag in it
}


class Settings(dict):
    def __init__(self):
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        try:
            saved = json.loads(SETTINGS_FILE.read_text())
        except (OSError, ValueError):
            saved = {}
        if "categories" not in saved and ("stages" in saved or "styles" in saved):
            # the first version had two fixed lists: they become the first two categories
            saved["categories"] = [{"name": "Round", "multiple": False, "tags": saved.get("stages", [])},
                                   {"name": "Style", "multiple": False, "tags": saved.get("styles", [])}]
        saved.pop("stages", None)
        saved.pop("styles", None)
        self.update(saved)

    def set(self, key, value):
        if self.get(key) != value:
            self[key] = value
            self.save()

    def save(self):
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        part = SETTINGS_FILE.with_name(f".{SETTINGS_FILE.name}.part")
        part.write_text(json.dumps(self, ensure_ascii=False, indent=2) + "\n")
        os.replace(part, SETTINGS_FILE)

    # -- tag categories --
    def category(self, name):
        return next((c for c in self["categories"] if c["name"] == name), None)

    def compose(self, tags):
        """A section's name from its tags: category order, then tag order ("top 8 popping")."""
        words, done = [], set()
        for c in self["categories"]:
            chosen = tags.get(c["name"], [])
            words += [t for t in c["tags"] if t in chosen] + [t for t in chosen if t not in c["tags"]]
            done.add(c["name"])
        for cat, chosen in tags.items():           # tags of categories that no longer exist
            if cat not in done:
                words += chosen
        return " ".join(words)

    def parse(self, name):
        """Tags per category for an old free-text name, plus the words that matched nothing."""
        rest, tags = f" {' '.join(name.lower().split())} ", {}
        pairs = sorted(((t, c["name"]) for c in self["categories"] for t in c["tags"]),
                       key=lambda p: -len(p[0]))
        for tag, cat in pairs:
            if f" {tag} " in rest and (self.category(cat)["multiple"] or cat not in tags):
                tags.setdefault(cat, []).append(tag)
                rest = rest.replace(f" {tag} ", " ", 1)
        return tags, rest.strip()
