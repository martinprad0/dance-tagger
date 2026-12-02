"""The videos being worked on (one or more folders): clips, their tags and the event sections.

Everything is saved as text files next to the videos:

    FOLDER/tags/<clip>.json      {"time": ..., "people": [...], "additional": [...], ...}
    FOLDER/tags/_sections.json   the sections that start in this folder: tags + first and last clip
"""

import json
import os
import struct
import time
from pathlib import Path

from .config import PALETTE, SECTIONS_FILE, TAG_DIR, VIDEO_EXTS, VIDEOS

MP4_EPOCH = 2082844800          # 1904-01-01 -> 1970-01-01


def clean(name):
    return " ".join(str(name).split())


def hms(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


def hm(t):
    return time.strftime("%H:%M", time.localtime(t))


def write_atomic(path, text):
    part = path.with_name(f".{path.name}.part")
    part.write_text(text)
    os.replace(part, path)


def video_files(folder):
    try:
        return sorted(f for f in Path(folder).iterdir() if f.is_file() and not f.name.startswith(".")
                      and f.suffix.lower() in VIDEO_EXTS)
    except OSError:
        return []


def dated_folders():
    return sorted((d for d in VIDEOS.iterdir() if d.is_dir() and d.name.isdigit()),
                  key=lambda d: d.name, reverse=True) if VIDEOS.is_dir() else []


def mp4_times(path):
    """(start epoch or None, duration s) from the mvhd box; None while the file has no moov yet."""
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size

        def boxes(start, end):
            pos = start
            while pos + 8 <= end:
                f.seek(pos)
                n, kind = struct.unpack(">I4s", f.read(8))
                head = 8
                if n == 1:
                    n, head = struct.unpack(">Q", f.read(8))[0], 16
                elif n == 0:
                    n = end - pos
                if n < head:
                    return
                yield kind, pos + head, pos + n
                pos += n

        for kind, a, b in boxes(0, size):
            if kind != b"moov":
                continue
            for k2, a2, _b2 in boxes(a, b):
                if k2 == b"mvhd":
                    f.seek(a2)
                    d = f.read(32)
                    if d[0] == 1:
                        created, _, scale, dur = struct.unpack(">QQIQ", d[4:32])
                    else:
                        created, _, scale, dur = struct.unpack(">IIII", d[4:20])
                    return (created - MP4_EPOCH if created else None), (dur / scale if scale else 0)
    return None


class Clip:
    def __init__(self, path, start, duration):
        self.path, self.name, self.stem = path, path.name, path.stem
        self.folder = path.parent
        self.start, self.duration = start, duration
        self.end = start + duration


class Day:
    """The clips of the chosen folders, in recording order. `settings` gives the tag categories."""

    def __init__(self, folders, settings):
        self.folders = [Path(f) for f in folders]
        self.settings = settings
        self.clips, self.pos, self.known = [], {}, {}
        self.tags = {}          # stem -> {"people": [...], "additional": [...]}
        self.sections = []      # the sections whose first and last clip are loaded
        self.hidden = []        # sections reaching into folders that are not loaded: kept as they are
        self.sec_of = []
        self.written = {}       # tag file -> text last written
        self.load()
        self.scan()
        self.save()             # files from an older version get the fields they miss

    # -- reading --
    def load(self):
        for folder in self.folders:
            tagdir = folder / TAG_DIR
            try:
                for s in json.loads((tagdir / SECTIONS_FILE).read_text())["sections"]:
                    s["_from"] = str(folder)
                    self.hidden.append(self.upgrade(s))
            except (OSError, ValueError, KeyError):
                pass
            for f in tagdir.glob("*.json") if tagdir.is_dir() else []:
                if f.name == SECTIONS_FILE:
                    continue
                try:
                    text = f.read_text()
                    d = json.loads(text)
                except (OSError, ValueError):
                    continue
                self.tags[f.stem] = {"people": list(d.get("people") or []),
                                     "additional": list(d.get("additional") or [])}
                self.written[f] = text

    def upgrade(self, s):
        """Sections from before the categories had only a name: find its tags in it."""
        if "tags" not in s:
            tags, rest = self.settings.parse(s.get("name", ""))
            s["tags"] = tags if not rest else {}
        s["tags"] = {c: (v if isinstance(v, list) else [v]) for c, v in s["tags"].items() if v}
        if s["tags"]:
            s["name"] = self.settings.compose(s["tags"])
        return s

    def scan(self):
        """Pick up the videos in the folders (new ones too). True when the list changed."""
        names = sorted(f for folder in self.folders for f in video_files(folder))
        if sorted(c.path for c in self.clips) == names:
            return False
        old = {c.path: c for c in self.clips}
        clips = []
        for f in names:
            if f in old:
                clips.append(old[f])
                continue
            try:
                t = mp4_times(f)
            except OSError:
                t = None
            if t is None:
                continue
            start, dur = t
            if start is None:                       # no creation date: file time = end of recording
                start = f.stat().st_mtime - dur
            clips.append(Clip(f, start, dur))
        clips.sort(key=lambda c: (c.start, c.name))
        changed = [c.path for c in clips] != [c.path for c in self.clips]
        self.clips = clips
        self.pos = {c.stem: i for i, c in enumerate(clips)}
        self.recompute()
        return changed

    def recompute(self):
        """Which section each clip is in, and the names used so far."""
        everything = self.sections + self.hidden
        here = lambda s: s["start"] in self.pos and s["end"] in self.pos      # noqa: E731
        self.sections = sorted((s for s in everything if here(s)), key=self.range_of)
        self.hidden = [s for s in everything if not here(s)]
        self.sec_of = [None] * len(self.clips)
        for s in self.sections:
            a, b = self.range_of(s)
            for i in range(a, b + 1):
                self.sec_of[i] = s
        self.known = {}
        for t in self.tags.values():
            for p in t["people"]:
                self.known.setdefault(p.lower(), [p, 0])[1] += 1

    def range_of(self, s):
        return tuple(sorted((self.pos[s["start"]], self.pos[s["end"]])))

    def tag(self, stem):
        return self.tags.setdefault(stem, {"people": [], "additional": []})

    def is_tagged(self, stem):
        t = self.tags.get(stem, {})
        return bool(t.get("people") or t.get("additional"))

    def canonical(self, name):
        """The spelling already used for this name (any case), else the name as typed."""
        name = clean(name)
        known = self.known.get(name.lower())
        return known[0] if known else name

    def rename_person(self, old, new):
        """Every clip tagged with `old` gets `new` instead. Returns how many clips changed."""
        n = []
        for i, c in enumerate(self.clips):
            people = self.tags.get(c.stem, {}).get("people", [])
            if old in people:
                k = people.index(old)
                if new in people:
                    people.pop(k)
                else:
                    people[k] = new
                n.append(i)
        self.recompute()
        self.save(n)
        return len(n)

    # -- sections --
    def _free(self, a, b, keep=None):
        """Take clips a..b out of every other section (those shrink, split in two, or go)."""
        rest = []
        for s in self.sections:
            if s is keep:
                rest.append(s)
                continue
            i, j = self.range_of(s)
            if j < a or i > b:
                rest.append(s)
                continue
            if i < a:
                rest.append({**s, "tags": dict(s["tags"]), "end": self.clips[a - 1].stem})
            if j > b:
                rest.append({**s, "tags": dict(s["tags"]), "start": self.clips[b + 1].stem})
        self.sections = rest

    def new_section(self, a, b):
        """A new section, without tags, over clips a..b."""
        used = [s.get("color", 0) for s in self.sections]
        color = min(range(len(PALETTE)), key=lambda k: (used.count(k), k))
        self._free(a, b)
        s = {"name": "", "tags": {}, "start": self.clips[a].stem, "end": self.clips[b].stem, "color": color}
        self.sections.append(s)
        self.save_sections()
        return s

    def set_tags(self, s, tags):
        s["tags"] = {c: v for c, v in tags.items() if v}
        s["name"] = self.settings.compose(s["tags"])
        self.save_sections()

    def set_edge(self, s, edge, i):
        """Move the start or the end of a section to clip i."""
        a, b = self.range_of(s)
        a, b = (i, max(b, i)) if edge == "start" else (min(a, i), i)
        s["start"], s["end"] = self.clips[a].stem, self.clips[b].stem
        self._free(a, b, keep=s)
        self.save_sections()

    def delete_section(self, s):
        if s in self.sections:
            self.sections.remove(s)
            self.save_sections()

    def recompose(self):
        """The tag categories changed: every section's name follows."""
        for s in self.sections + self.hidden:
            if s.get("tags"):
                s["name"] = self.settings.compose(s["tags"])
        self.save_sections()

    # -- writing --
    def record(self, i):
        c, t, s = self.clips[i], self.tags.get(self.clips[i].stem, {}), self.sec_of[i]
        time_tags, tags = {}, (s.get("tags") or {}) if s else {}
        order = [c["name"] for c in self.settings["categories"]]
        for cat in sorted(tags, key=lambda c: order.index(c) if c in order else len(order)):
            meta, chosen = self.settings.category(cat), tags[cat]
            time_tags[cat] = chosen if meta and meta["multiple"] else chosen[0] if len(chosen) == 1 else chosen
        return {"time": (clean(s["name"]) or None) if s else None,
                "people": t.get("people", []),
                "additional": t.get("additional", []),
                "time_tags": time_tags,
                "video": c.name,
                "recorded": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(c.start)),
                "duration_s": round(c.duration, 2)}

    def save(self, indices=None):
        """Write the tag file of these clips (all by default) when its content changed."""
        for i in range(len(self.clips)) if indices is None else indices:
            c, rec = self.clips[i], self.record(i)
            path = c.folder / TAG_DIR / f"{c.stem}.json"
            if not (rec["time"] or rec["people"] or rec["additional"]):
                if path in self.written:
                    path.unlink(missing_ok=True)
                    del self.written[path]
                continue
            text = json.dumps(rec, ensure_ascii=False, indent=2) + "\n"
            if self.written.get(path) != text:
                path.parent.mkdir(exist_ok=True)
                write_atomic(path, text)
                self.written[path] = text

    def save_sections(self):
        """Each folder's _sections.json: the sections starting in it, and the hidden ones it had."""
        for s in self.sections:
            s["_from"] = str(self.clips[self.pos[s["start"]]].folder)
        for folder in self.folders:
            mine = [{k: v for k, v in s.items() if not k.startswith("_")}
                    for s in self.sections + self.hidden if s.get("_from") == str(folder)]
            path = folder / TAG_DIR / SECTIONS_FILE
            if mine or path.exists():
                path.parent.mkdir(exist_ok=True)
                write_atomic(path, json.dumps({"sections": mine}, ensure_ascii=False, indent=2) + "\n")
        self.recompute()
        self.save()
