#!/usr/bin/env python3
"""Build an event folder from tagged videos: every video that is not discarded, plus folders of
links by person and by moment. Nothing is ever copied twice: People/ and Moments/ hold relative
symlinks into Files/, so the tree can be moved or synced (rsync -a keeps the links) as a whole.

    tools/export_event.py FOLDER [FOLDER ...] --out ~/Videos/MyJam2026 [-n]

    OUT/Files/<video>                         the videos (not discarded)
    OUT/People/<person>/<k> - <section>_<n>.MP4         -> ../../Files/<video>
    OUT/People/<person>/<k> - <section>_misc[_<n>].MP4  misc clips: numbered only when several
          (<k> = 01, 02, … the person's clips in recording order, so the folder sorts by date)
    OUT/Moments/<style>/<round>/<names>[_<n>].MP4       -> ../../../Files/<video>
          ("Other" when a style or round is missing; numbered when the same names come back)

Numbers go from the earliest clip to the latest, so they follow the rounds. --labels renames
tags in the names only (prelims -> Filtros); the tag files keep the tags. Unwanted clips get
"[MAL GRABADO LO SIENTO] " in front of their link names.
    OUT/Metadata/tags/<video>.json            the tag files
    OUT/Metadata/import_metadata/<video>.*    the camera metadata (when import-metadata saved it)

Audio (--audio):
    aac   (default) the video stream is copied bit for bit, the audio becomes AAC 320k: MP4 with
          HEVC + AAC is what Instagram and phone galleries take (FLAC in MP4 is not)
    copy  the files exactly as they are (hard links when OUT is on the same disk)

The originals are only read. Run it again at any time: finished videos are skipped and the link
folders are rebuilt from the current tags. Metadata/tags keeps only the files of exported videos.

Edited videos (made by hand, e.g. in Resolve): OUT/Files/<video stem>_edit.MP4, their tag files
OUT/Metadata/tags/<video stem>_edit.json ("edited" in additional, "edited_from": the source) and
links in OUT/Edited/<section>/. This script never builds or removes them: they are not clips of
the camera folders, and their tag files survive the Metadata/tags cleanup.

--links-only: for a copy of OUT where the original videos are not (the server). The videos are the
ones already in OUT/Files and their tags come from FOLDER/tags; nothing is encoded, only People/,
Moments/ and Metadata/ are rebuilt. A video that became discarded loses its links (its file in
Files/ stays). Used by tools/update_event.py.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".m4v"}
UNSAFE = re.compile(r'[\\/:*?"<>|]')         # not allowed in names on Windows / SMB clients


EDIT_SUFFIX = "_edit"     # OUT/Files/<stem>_edit.MP4: an edited video, not a camera clip


def is_edit(stem):
    return stem.endswith(EDIT_SUFFIX)


def safe(name):
    return UNSAFE.sub("_", " ".join(str(name).split())).rstrip(". ") or "_"


def log(msg):
    print(msg, flush=True)


def clips(folders):
    """(video path, tag record) of every video in the folders, discarded ones included."""
    out = []
    for folder in folders:
        tags = {}
        for f in (folder / "tags").glob("*.json"):
            if f.name != "_sections.json":
                tags[f.stem] = json.loads(f.read_text())
        for v in sorted(folder.iterdir()):
            if v.is_file() and not v.name.startswith(".") and v.suffix.lower() in VIDEO_EXTS:
                out.append((v, tags.get(v.stem, {})))
    return out


def clips_from_files(folders, files):
    """--links-only: (video path in its folder, tag record) of every video already in OUT/Files.
    The path may not exist; only its name and folder (for tags/ and import_metadata/) are used."""
    tags, home = {}, {}
    for folder in folders:
        for f in (folder / "tags").glob("*.json"):
            if f.name != "_sections.json":
                tags[f.stem] = json.loads(f.read_text())
                home[f.stem] = folder
    out = []
    for v in sorted(files.iterdir()):
        if v.is_file() and not v.name.startswith(".") and v.suffix.lower() in VIDEO_EXTS and not is_edit(v.stem):
            out.append(((home.get(v.stem) or folders[0]) / v.name, tags.get(v.stem, {})))
    return out


LABELS = {}      # {category: {tag: label}} from --labels: "prelims" -> "Filtros" in the names


def tag_of(rec, cat):
    v = (rec.get("time_tags") or {}).get(cat)
    names = LABELS.get(cat, {})
    vals = [names.get(t, t) for t in (v if isinstance(v, list) else [v]) if t]
    return safe(" ".join(vals)) if vals else "Other"


def section_of(rec):
    """The section name for People/ links: the tags in their order, with the labels."""
    tt = rec.get("time_tags") or {}
    labelled = any(t in LABELS.get(cat, {}) for cat, v in tt.items()
                   for t in (v if isinstance(v, list) else [v]))
    if not labelled:
        return safe(rec.get("time") or "Other")
    parts = []
    for cat, v in tt.items():
        parts += [LABELS.get(cat, {}).get(t, t) for t in (v if isinstance(v, list) else [v]) if t]
    return safe(" ".join(parts) or rec.get("time") or "Other")


def timecode(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream_tags=timecode", "-of", "default=nw=1:nk=1", str(path)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout.strip() or None


def video_codec(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout.strip()


def stream_hash(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
                        "-c", "copy", "-f", "streamhash", "-hash", "md5", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout.strip() if r.returncode == 0 else None


def export_file(src, dst, audio):
    """src -> dst, through a .part file. With aac, checks the video stream came through unchanged."""
    part = dst.with_name(f".{dst.name}.part")
    part.unlink(missing_ok=True)
    try:
        if audio == "copy":
            try:
                os.link(src, part)
            except OSError:
                shutil.copy2(src, part)
        else:
            cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-v", "error", "-i", str(src),
                   "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",
                   "-map_metadata", "0", "-map_metadata:s:v", "0:s:v", "-map_metadata:s:a", "0:s:a",
                   "-movflags", "+faststart"]
            if video_codec(src) == "hevc":
                cmd += ["-tag:v", "hvc1"]          # what Apple devices need; H.264 keeps avc1
            tc = timecode(src)
            if tc:
                cmd += ["-timecode", tc]
            r = subprocess.run(cmd + ["-f", "mp4", str(part)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL)
            if r.returncode:
                raise RuntimeError(r.stderr.strip()[-300:])
            if stream_hash(src) != stream_hash(part):
                raise RuntimeError("the video stream changed in the remux")
            st = src.stat()
            os.utime(part, (st.st_atime, st.st_mtime))
        part.rename(dst)
    finally:
        part.unlink(missing_ok=True)


UNWANTED = "[MAL GRABADO LO SIENTO] "


def link_names(keep, style_cat, round_cat):
    """{video name: [(path relative to OUT, ...)]}: the People and Moments names of every video,
    numbered in recording order."""
    order = sorted(keep, key=lambda vr: (vr[1].get("recorded") or "", vr[0].name))
    out = {}

    def add(v, r, *parts, number=""):
        prefix = UNWANTED if "unwanted" in r.get("additional", []) else ""
        *dirs, name = parts
        out.setdefault(v.name, []).append(Path(*dirs, number + prefix + name + v.suffix))

    # People/<person>/<section>_<n>, misc apart: <section>_misc, or _misc_<n> when several
    groups = {}
    for v, r in order:
        section = section_of(r)
        misc = "misc" in r.get("additional", [])
        for person in r.get("people", []):
            groups.setdefault((safe(person), section, misc), []).append((v, r))
    names = {}
    for (person, section, misc), items in groups.items():
        for n, (v, r) in enumerate(items, 1):
            if misc:
                name = f"{section}_misc" + (f"_{n}" if len(items) > 1 else "")
            else:
                name = f"{section}_{n}"
            names[(person, v.name)] = name
    # every file of a person starts with its place in that person's recording order ("01 - "),
    # so sorting the folder by name sorts it by date
    for person in sorted({p for p, _ in names}):
        mine = [(v, r) for v, r in order if (person, v.name) in names]
        width = max(2, len(str(len(mine))))
        for k, (v, r) in enumerate(mine, 1):
            add(v, r, "People", person, names[(person, v.name)], number=f"{k:0{width}d} - ")

    # Moments/<style>/<round>/<names>, _<n> when the same names appear more than once there
    groups = {}
    for v, r in order:
        label = safe(" & ".join(r.get("people", [])) or "Unknown")
        groups.setdefault((tag_of(r, style_cat), tag_of(r, round_cat), label), []).append((v, r))
    for (style, rnd, label), items in groups.items():
        for n, (v, r) in enumerate(items, 1):
            add(v, r, "Moments", style, rnd, label + (f"_{n}" if len(items) > 1 else ""))
    return out


def link(target, at):
    at.parent.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(target, at.parent)
    if at.is_symlink() or at.exists():
        at.unlink()
    at.symlink_to(rel)


def clear_links(folder):
    """Remove the symlinks (and then empty folders) of an earlier run; never real files."""
    if not folder.is_dir():
        return
    for p in sorted(folder.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if p.is_symlink():
            p.unlink()
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--audio", choices=["aac", "copy"], default="aac")
    p.add_argument("--style", default="Style", help="category for the first Moments level (default Style)")
    p.add_argument("--round", default="Round", help="category for the second Moments level (default Round)")
    p.add_argument("--labels", default="{}",
                   help='JSON {category: {tag: label}} used in the link names, e.g. {"Round": {"prelims": "Filtros"}}')
    p.add_argument("--links-only", action="store_true",
                   help="videos from OUT/Files, no encoding: rebuild People/, Moments/, Metadata/")
    p.add_argument("-n", "--dry-run", action="store_true")
    args = p.parse_args()

    out = args.out.expanduser()
    LABELS.update(json.loads(args.labels))
    folders = [f.expanduser().resolve() for f in args.folders]
    if args.links_only:
        if not (out / "Files").is_dir():
            sys.exit(f"{out / 'Files'} does not exist")
        every = clips_from_files(folders, out / "Files")
    else:
        every = clips(folders)
    keep = [(v, r) for v, r in every if "discarded" not in r.get("additional", [])]
    names = {}
    for v, _r in keep:
        if v.name in names:
            sys.exit(f"two videos named {v.name}: {names[v.name]} and {v}")
        names[v.name] = v
    size = sum((out / "Files" / v.name if args.links_only else v).stat().st_size for v, _ in keep)
    people = sorted({safe(n) for _, r in keep for n in r.get("people", [])}, key=str.lower)
    moments = sorted({(tag_of(r, args.style), tag_of(r, args.round)) for _, r in keep})
    log(f"{len(every)} videos, {len(every) - len(keep)} discarded -> {len(keep)} to export "
        f"({size / 1e9:.1f} GB), {len(people)} people, {len(moments)} moments, audio: {args.audio}")
    if args.dry_run:
        names = link_names(keep, args.style, args.round)
        every_link = [p for ps in names.values() for p in ps]
        if len(set(every_link)) != len(every_link):
            log("    WARNING: two links with the same name")
        for v, _r in keep[:6]:
            for rel in names.get(v.name, []):
                log(f"    {v.name}  ->  {rel}")
        for s, r in moments:
            n = sum(1 for _, rec in keep if (tag_of(rec, args.style), tag_of(rec, args.round)) == (s, r))
            log(f"    Moments/{s}/{r}: {n}")
        return 0

    files = out / "Files"
    files.mkdir(parents=True, exist_ok=True)
    failed = 0
    for k, (v, _r) in enumerate(keep, 1):
        dst = files / v.name
        if dst.exists() or args.links_only:
            continue
        try:
            export_file(v, dst, args.audio)
            log(f"  [{k}/{len(keep)}] {v.name}")
        except Exception as e:
            failed += 1
            log(f"  [{k}/{len(keep)}] {v.name} FAILED: {e}")

    clear_links(out / "People")
    clear_links(out / "Moments")
    names = link_names(keep, args.style, args.round)
    for v, r in keep:
        target = files / v.name
        if not target.exists():
            continue
        for rel in names.get(v.name, []):
            link(target, out / rel)
        for src_dir, sub in ((v.parent / "tags", "tags"), (v.parent / "import_metadata", "import_metadata")):
            for m in src_dir.glob(f"{v.stem}.*"):
                (out / "Metadata" / sub).mkdir(parents=True, exist_ok=True)
                shutil.copy2(m, out / "Metadata" / sub / m.name)
    # tag files of videos that are no longer exported (discarded since) go away; edits' stay
    kept = {v.stem for v, _r in keep}
    for m in (out / "Metadata" / "tags").glob("*.json"):
        if m.stem not in kept and not is_edit(m.stem):
            m.unlink()
    log(f"done: {out}" + (f"  ({failed} FAILED, run again)" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
