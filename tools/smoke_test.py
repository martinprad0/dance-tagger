#!/usr/bin/env python3
"""Smoke test of Dance Tagger on a throwaway copy of a real folder. The real tags are never touched.

    tools/smoke_test.py [FOLDER]      default: the newest dated folder in ~/Videos/ZV-E10

It symlinks FOLDER's videos into a temporary folder, copies its tags/, uses a temporary settings
folder and people directory, opens the real window (it shows on screen for ~10 s), drives the app
through its methods and prints PASS/FAIL per check. Exit status 1 when a check fails.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="dance_tagger_test_"))
import os  # noqa: E402
os.environ["XDG_CONFIG_HOME"] = str(TMP / "config")          # before tagger.config is imported

from gi.repository import GLib, Gtk  # noqa: E402

import tagger.config as config  # noqa: E402
from tagger.app import App  # noqa: E402
from tagger.model import clean, dated_folders, video_files  # noqa: E402
from tagger.people_db import PeopleDB  # noqa: E402

failed = []
held = []


def check(name, ok, info=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   ({info})" if info else ""))
    if not ok:
        failed.append(name)


def make_copy(src):
    """Symlinks of src's videos, except the 4th one: it "arrives" later, like during an import."""
    day = TMP / src.name
    day.mkdir()
    vids = video_files(src)
    for f in vids[:3] + vids[4:]:
        (day / f.name).symlink_to(f)
    held.append(vids[3])
    if (src / config.TAG_DIR).is_dir():
        shutil.copytree(src / config.TAG_DIR, day / config.TAG_DIR)
    real_settings = Path.home() / ".config" / "dance_tagger" / "settings.json"
    (TMP / "config" / "dance_tagger").mkdir(parents=True)
    if real_settings.exists():
        shutil.copy(real_settings, TMP / "config" / "dance_tagger" / "settings.json")
    return day


class Fake:
    """Stands in for the gesture in click handlers."""
    def __init__(self, state=0):
        self.state = state

    def get_current_event_state(self):
        return self.state

    def set_state(self, _s):
        pass


def steps(app, day_dir):
    yield 1.5
    day, tl = app.day, app.timeline
    tf = lambda i: json.loads((day.clips[i].folder / "tags" / f"{day.clips[i].stem}.json").read_text()) \
        if (day.clips[i].folder / "tags" / f"{day.clips[i].stem}.json").exists() else None  # noqa: E731
    check("clips load", len(day.clips) > 3, f"{len(day.clips)} clips")
    check("an open clip by default (the first)", app.cur == 0)

    # a section to work on: make one over clips 2..5 if there are none
    if not day.sections:
        app.select(2)
        app.select(5, extend=True)
        app.new_section()
    s = day.sections[0]
    a, b = day.range_of(s)

    # tags: pick one tag of the first category
    cat = app.settings["categories"][0]
    app.pick_section(s)
    app.sections.chips[(cat["name"], cat["tags"][0])].set_active(True)
    check("chip names the section", cat["tags"][0] in s["name"], s["name"])
    check("tag file has time + time_tags", tf(a)["time"] == s["name"] and cat["name"] in tf(a)["time_tags"])

    # double-click a band: picks it and opens its first clip
    x0, x1 = tl.bounds(s)
    app.select(len(day.clips) - 1)
    tl.on_click(Fake(), 2, (x0 + x1) / 2, 15)
    check("double-click band opens first clip", app.section is s and app.cur == a)

    # people: type, open another clip -> saved on the first one
    p = app.people
    p.rows[-1][1].set_text("Smoke Test Person")
    app.select(a + 1)
    check("names saved when another clip opens", "Smoke Test Person" in tf(a)["people"])

    # drag the right border one clip further and back
    x0, x1 = tl.bounds(s)
    tl.on_drag_begin(Fake(), x1, 15)
    check("border grabbed", tl.drag is not None and tl.drag["edge"] == "end")
    target = day.clips[min(b + 1, len(day.clips) - 1)]
    tl.on_drag_update(Fake(), tl.x_of(target.end) - x1, 0)
    tl.on_drag_end(Fake(), 0, 0)
    check("drag end grows the section", day.range_of(s)[1] == min(b + 1, len(day.clips) - 1), day.range_of(s))
    x0, x1 = tl.bounds(s)
    tl.on_drag_begin(Fake(), x0, 15)
    tl.on_drag_update(Fake(), tl.x_of(day.clips[a + 1].start) - x0, 0)
    tl.on_drag_end(Fake(), 0, 0)
    check("drag start shrinks the section", day.range_of(s)[0] == a + 1, day.range_of(s))
    check("the clip left out has no time tag", (tf(a) or {}).get("time") is None)

    # zoom keeps the open clip where it is on screen, also with fast wheel steps
    tl.fit()
    yield 0.3
    app.select(len(day.clips) * 2 // 3)
    yield 0.3
    adj = tl.get_hadjustment()
    c = day.clips[app.cur]
    mid = lambda: tl.x_of((c.start + c.end) / 2) - adj.get_value()       # noqa: E731
    before = mid()
    for _ in range(6):                     # six wheel steps before GTK lays anything out
        tl.zoom(1.25)
    yield 0.5
    check("fast zoom-in stays on the open clip", abs(mid() - before) < 3, f"{before:.0f}px -> {mid():.0f}px")
    for _ in range(4):
        tl.zoom(0.8)
    yield 0.5
    check("fast zoom-out stays on the open clip", abs(mid() - before) < 3, f"{before:.0f}px -> {mid():.0f}px")
    for _ in range(8):
        tl.zoom(1.25)
    yield 0.5
    adj.set_value(0)                       # the open clip off screen: the zoom brings it to the middle
    yield 0.2
    check("(clip is off screen now)", not 0 <= mid() <= adj.get_page_size(), f"{mid():.0f}px")
    tl.zoom(1.25)
    yield 0.5
    check("zoom with the clip off screen centres it", abs(mid() - adj.get_page_size() / 2) < 3,
          f"{mid():.0f}px of {adj.get_page_size():.0f}")

    # the overwrite bug: a video arrives in front of the open clip while names are being typed
    k = len(day.clips) - 3
    app.select(k)
    victim, target = day.clips[k - 1].stem, day.clips[k].stem
    before_victim = list(day.tags.get(victim, {}).get("people", []))
    p.rows[-1][1].set_text("Arrival Test")           # typed, not saved yet
    (day_dir / held[0].name).symlink_to(held[0])
    app.rescan()
    check("rescan keeps the same clip open", day.clips[app.cur].stem == target)
    app.select(app.cur + 1)                         # saves the boxes
    check("names land on their own clip", "Arrival Test" in day.tags.get(target, {}).get("people", []))
    check("the previous clip is untouched", day.tags.get(victim, {}).get("people", []) == before_victim)

    # same as 2 clips ago, reset
    app.select(k)
    p.set_people(["Turn A"])
    app.select(k + 2)
    p.same_as_2_ago()
    check("same as 2 clips ago", day.tags[day.clips[k + 2].stem]["people"] == ["Turn A"])
    p.toggle_flag("misc")
    p.reset()
    t = day.tags[day.clips[k + 2].stem]
    check("reset clears people and flags", t["people"] == [] and t["additional"] == [])

    # bars under the clips
    bc = tl.bar_color
    check("bar colours", bc({"people": ["x"]}) == (0.3, 0.9, 0.4) and bc({"additional": ["misc"]})[0] > 0.9
          and bc({"additional": ["unwanted", "misc"]}) == (0.9, 0.2, 0.2)
          and bc({"additional": ["discarded"]}) == (0.6, 0.6, 0.6) and bc({}) is None)

    # filter autocomplete: only people of the same section
    s = day.sections[0]
    a2, _b2 = day.range_of(s)
    app.select(a2)
    p.set_people(["Inside Person"])
    outside = next(i for i, x in enumerate(day.sec_of) if x is None or clean(x["name"]) != clean(s["name"]))
    app.select(outside)
    p.set_people(["Outside Person"])
    app.select(a2 + 1)
    app.settings["filter_people"], app.settings["filter_by"] = True, ""
    p.rows[-1][1].set_text("person")
    got = p.suggestions()
    check("filter autocomplete", "Inside Person" in got and "Outside Person" not in got, got[:5])
    app.settings["filter_people"] = False
    got = p.suggestions()
    check("no filter: everyone", "Inside Person" in got and "Outside Person" in got)
    p.rows[-1][1].set_text("")

    # people tab: require / exclude a section tag
    d = app.directory
    d.refresh()
    key = next(iter((cat, tg) for cat, ts in s["tags"].items() for tg in ts))
    d.cycle(key)
    check("people filter: require", d.passes("Inside Person") and not d.passes("Outside Person"))
    d.cycle(key)
    check("people filter: exclude", not d.passes("Inside Person") and d.passes("Outside Person"))
    d.clear_filter()

    # people tab: the person's videos; clicking one opens it in Tagging (without playing meanwhile)
    app.show_page("people")
    yield 0.3
    d.show_person("Inside Person")
    lists = []
    def walk(w):
        while w:
            if isinstance(w, Gtk.ListBox):
                lists.append(w)
            walk(w.get_first_child())
            w = w.get_next_sibling()
    walk(d.form.get_first_child())
    lb = lists[0] if lists else None
    row = lb.get_row_at_index(0) if lb else None
    check("person's videos listed", row is not None and day.clips[row.index].stem == day.clips[a2].stem)
    app.select(len(day.clips) - 1)              # something else open first
    lb.emit("row-activated", row)
    check("clicking a video makes it the open clip", app.cur == row.index)
    yield 1.0
    check("no playback while on the People tab", not app.player.media.get_playing())
    app.show_page("tagging")
    yield 1.0
    check("playback starts back on Tagging", app.player.media.get_playing())

    # clips tab search: people and sections
    cl = app.clips
    cl.search.set_text("inside pers")
    cl.on_search()
    shown = [i for i, r in cl.rows.items() if cl.keep(r)]
    check("clip search by person", shown == [a2], shown[:5])
    cl.search.set_text(clean(s["name"]))
    cl.on_search()
    shown = [i for i, r in cl.rows.items() if cl.keep(r)]
    check("clip search by section", shown and all(day.sec_of[i] and day.sec_of[i]["name"] == s["name"]
                                                  for i in shown), f"{len(shown)} clips")
    cl.search.set_text("")
    cl.on_search()

    # tag settings: add a category, reorder, rename a tag
    ts = app.tag_settings
    ts.new_cat.set_text("SmokeCat")
    ts.add_category()
    ts.move_category("SmokeCat", app.settings["categories"][0]["name"])
    check("category added first", app.settings["categories"][0]["name"] == "SmokeCat")
    ts.delete_category("SmokeCat")
    first = app.settings["categories"][0]
    order = list(first["tags"])
    ts.shift_tag(first["name"], order[0], 1)
    check("move a tag right", first["tags"][:2] == [order[1], order[0]])
    ts.shift_tag(first["name"], order[0], -1)

    # people directory: other names
    app.people_db.people["Smoke Alias Person"] = {"other_names": ["smokey"]}
    check("other name -> directory name", app.canonical("SMOKEY") == "Smoke Alias Person")

    # player
    yield 2.0
    m = app.player.media
    check("player plays", m is not None and m.get_error() is None and m.is_prepared())
    app.quit()


def main():
    src = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else dated_folders()[0]
    day_dir = make_copy(src)
    print(f"testing on a copy of {src} in {TMP}")
    app = App([day_dir])
    app.people_db = PeopleDB(TMP / "people.json")
    gen = steps(app, day_dir)

    def run():
        try:
            GLib.timeout_add(int(next(gen) * 1000), run)
        except StopIteration:
            pass
        except Exception as e:                  # a crash is a failure too
            import traceback
            traceback.print_exc()
            failed.append(f"crash: {e}")
            app.quit()
        return False
    GLib.timeout_add(300, run)
    app.run([])
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{'ALL PASSED' if not failed else 'FAILED: ' + ', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
