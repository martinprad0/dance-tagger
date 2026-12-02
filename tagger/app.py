"""The window, in four tabs:

    Folders       which folders are worked on, refreshing them              folders.py
    Tagging       timeline, clips/sections, player, people of the clip      timeline, clips, sections, player, people
    People        the people directory and its fields                       directory.py, people_db.py
    Tag settings  categories and tags for the sections                      tag_settings.py

The app keeps what is selected (open clip, timeline range, picked section) and connects the panels.
"""

import sys
from pathlib import Path

from gi.repository import GLib, Gtk

from .clips import Clips
from .config import FLAGS, Settings
from .directory import Directory
from .folders import Folders
from .model import Day, clean, dated_folders, hm, hms
from .people import People
from .people_db import PeopleDB
from .player import Player
from .sections import Sections
from .tag_settings import TagSettings
from .timeline import Timeline
from .widgets import install_css, label


class App(Gtk.Application):
    def __init__(self, folders):
        super().__init__(application_id=None)
        self.settings = Settings()
        self.people_db = PeopleDB()
        self.folders = [str(f) for f in folders]
        self.day = None
        self.cur = None           # the open clip (player + people)
        self.sel = None           # (first, last) clip selected on the timeline
        self.anchor = None
        self.section = None       # the picked section

    # -- building --
    def do_shutdown(self):
        """Closing: save the boxes, and stop the video before the window (and its GL context) goes;
        a pipeline still decoding at exit crashes in GStreamer's GL thread."""
        if getattr(self, "player", None):
            if self.cur is not None:
                self.people.commit()
            self.player.stop()
        Gtk.Application.do_shutdown(self)

    def do_activate(self):
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        install_css()
        win = self.win = Gtk.ApplicationWindow(application=self, title="Dance Tagger")
        win.set_default_size(1700, 1000)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        header = Gtk.HeaderBar(title_widget=Gtk.StackSwitcher(stack=self.stack))
        win.set_titlebar(header)
        win.set_child(self.stack)

        tagging = self.build_tagging()
        self.folders_page = Folders(self)
        self.directory = Directory(self)
        self.tag_settings = TagSettings(self)
        self.stack.add_titled(self.folders_page, "folders", "Folders")
        self.stack.add_titled(tagging, "tagging", "Tagging")
        self.stack.add_titled(self.directory, "people", "People")
        self.stack.add_titled(self.tag_settings, "tags", "Tag settings")
        self.stack.connect("notify::visible-child-name", self.on_page)

        self.build_shortcuts()
        self.open_day()
        self.show_page("tagging")
        win.present()
        GLib.timeout_add_seconds(20, self.rescan)

    def build_tagging(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("start", "end", "bottom"):
            getattr(root, f"set_margin_{side}")(8)
        bar = Gtk.Box(spacing=6)
        self.status = label(css=("dim",), hexpand=True)
        bar.append(self.status)
        self.flash_label = label(css=("dim",))
        bar.append(self.flash_label)
        for icon, tip, cb in (("zoom-out-symbolic", "Zoom out (Ctrl+wheel)", lambda: self.timeline.zoom(0.66)),
                              ("zoom-in-symbolic", "Zoom in (Ctrl+wheel)", lambda: self.timeline.zoom(1.5)),
                              ("zoom-fit-best-symbolic", "Whole timeline", lambda: self.timeline.fit())):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip)
            b.connect("clicked", lambda _b, cb=cb: cb())
            bar.append(b)
        root.append(bar)
        self.timeline = Timeline(self)
        root.append(self.timeline)

        self.clips = Clips(self)
        self.sections = Sections(self)
        self.player = Player(self)
        self.people = People(self)
        self.tabs = Gtk.Notebook()
        self.tabs.set_size_request(400, -1)
        self.tabs.append_page(self.clips, Gtk.Label(label="Clips"))
        self.tabs.append_page(self.sections, Gtk.Label(label="Sections (time)"))
        right = Gtk.Paned(start_child=self.player, end_child=self.people,
                          resize_end_child=False, shrink_end_child=False)
        root.append(Gtk.Paned(start_child=self.tabs, end_child=right, resize_start_child=False, vexpand=True))
        return root

    def build_shortcuts(self):
        sc = Gtk.ShortcutController(scope=Gtk.ShortcutScope.GLOBAL,
                                    propagation_phase=Gtk.PropagationPhase.CAPTURE)

        def add(accel, fn):
            def run(*_a):
                if self.stack.get_visible_child_name() != "tagging":
                    return False                    # the other tabs keep their keys
                fn()
                return True
            sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(accel), Gtk.CallbackAction.new(run)))
        for flag, _text, _icon, accel in FLAGS:
            add(accel, lambda f=flag: self.people.toggle_flag(f))
        add("<Control>r", self.people.same_as_2_ago)
        add("<Control>n", self.next_untagged)
        add("<Control>s", self.player.replay)
        add("<Control>space", self.player.play_pause)
        add("<Alt>Left", lambda: self.player.seek_rel(-5))
        add("<Alt>Right", lambda: self.player.seek_rel(5))
        add("Page_Up", lambda: self.step(-1))
        add("Page_Down", lambda: self.step(1))
        add("<Control>i", lambda: self.section_edge("start"))
        add("<Control>o", lambda: self.section_edge("end"))
        self.win.add_controller(sc)

    def show_page(self, name):
        self.stack.set_visible_child_name(name)

    def on_page(self, *_):
        page = self.stack.get_visible_child_name()
        if page != "tagging" and self.cur is not None:
            self.people.commit()
            self.player.pause()
        if page == "people":
            self.directory.refresh()
        elif page == "folders":
            self.folders_page.fill()
        elif page == "tagging":
            self.people.refresh()
            self.people.focus()
            self.player.resume()

    def flash(self, text):
        self.flash_label.set_label(text)
        GLib.timeout_add_seconds(8, lambda: self.flash_label.get_label() == text and self.flash_label.set_label(""))

    # -- the folders --
    def set_folders(self, folders):
        if self.cur is not None:
            self.people.commit()
        self.folders = [str(f) for f in folders]
        self.settings.set("folders", self.folders)
        self.open_day()
        self.folders_page.fill()

    def open_day(self):
        self.day = Day(self.folders, self.settings)
        self.cur = self.sel = self.anchor = self.section = None
        self.player.stop()
        self.clips.rebuild()
        self.sections.rebuild()
        self.sections.show_picked()
        self.people.show_clip()
        self.timeline.resize()
        GLib.idle_add(lambda: self.timeline.fit() and False)
        if self.day.clips:
            self.select(0)                  # there is always an open clip: the first one to begin with
        self.update_status()

    def rescan(self):
        """New videos (an import running): reload the list, keeping the same clips open/selected.
        The positions are turned into file stems BEFORE the list changes: a new clip sorted in
        front of the open one moves every position by one."""
        if not self.day:
            return True
        stem = lambda i: self.day.clips[i].stem       # noqa: E731
        cur = stem(self.cur) if self.cur is not None else None
        sel = [stem(i) for i in self.sel] if self.sel else None
        anchor = stem(self.anchor) if self.anchor is not None else None
        if self.day.scan():
            self.clips.rebuild()
            self.sections.rebuild()
            self.timeline.resize()
            pos = self.day.pos
            self.cur, self.anchor = pos.get(cur), pos.get(anchor)
            self.sel = tuple(pos[s] for s in sel) if sel and all(s in pos for s in sel) else None
            if self.section not in self.day.sections:
                self.pick_section(None)
            if self.cur is None and self.day.clips:   # the open clip went away
                self.select(0)
            else:
                self.people.refresh()
            self.update_status()
        return True

    # -- the open clip --
    def select(self, i, extend=False):
        """Open clip i (its saved tags show; the previous clip's are saved first), or with
        extend, select the range from the last opened clip to i."""
        if not self.day.clips:
            return
        i = max(0, min(i, len(self.day.clips) - 1))
        if extend and self.anchor is not None:
            self.sel = (min(self.anchor, i), max(self.anchor, i))
        else:
            self.anchor, self.sel = i, (i, i)
            if i != self.cur:
                self.people.commit()
                self.cur = i
                self.player.load(self.day.clips[i], play=self.stack.get_visible_child_name() == "tagging")
                self.people.show_clip()
                self.clips.show(i)
        self.sections.show_selection(self.selection_text())
        self.timeline.redraw()
        self.timeline.show_clip(i)
        self.clips.list.invalidate_filter()

    def selection_text(self):
        if not self.sel:
            return "Nothing selected"
        a, b = self.sel
        c = self.day.clips
        return f"Selected: {b - a + 1} clip(s), {hms(c[a].start)} – {hms(c[b].end)}"

    def step(self, d):
        if self.cur is not None:
            self.select(self.cur + d)

    def next_untagged(self):
        n = len(self.day.clips)
        start = self.cur if self.cur is not None else -1
        for k in range(1, n + 1):
            i = (start + k) % n
            if not self.day.is_tagged(self.day.clips[i].stem):
                self.select(i)
                return
        self.flash("Every clip has people or tags.")

    def focus_people(self):
        self.people.focus()

    def canonical(self, name):
        """How a typed name is saved: the directory's name for an "other name", else the
        spelling already in use (any case), else as typed."""
        name = clean(name)
        if not name:
            return ""
        alias = self.people_db.aliases().get(name.lower())
        if alias:
            return alias
        for n in self.people_db.people:
            if n.lower() == name.lower():
                return n
        return self.day.canonical(name)

    def changed(self, stem):
        """A clip's tags changed (the clip is named by its stem, never by its position):
        save its file and show it everywhere."""
        i = self.day.pos.get(stem)
        if i is None:
            return
        self.day.recompute()
        self.day.save([i])
        self.clips.update(i)
        self.people.refresh()
        self.people.show_saved(stem)
        self.timeline.redraw()
        self.update_status()

    def people_changed(self):
        """Names changed in the People tab (rename): show the clips again."""
        self.clips.update_all()
        if self.cur is not None:
            self.people.show_clip()
        self.timeline.redraw()

    # -- sections --
    def pick_section(self, s):
        self.section = s
        if s is not None:
            a, b = self.day.range_of(s)
            self.anchor, self.sel = a, (a, b)
            self.timeline.show_clip(a)
            self.sections.show_selection(self.selection_text())
        self.sections.show_picked()
        self.timeline.redraw()
        self.clips.list.invalidate_filter()

    def open_section(self, s):
        """Pick the section and open its first clip."""
        a, b = self.day.range_of(s)
        self.select(a)
        self.pick_section(s)

    def new_section(self):
        if not self.day.clips:
            return
        a, b = self.sel or (self.cur or 0, self.cur or 0)
        s = self.day.new_section(a, b)
        self.sections_changed()
        self.pick_section(s)
        self.tabs.set_current_page(1)

    def delete_section(self):
        if self.section is not None:
            self.day.delete_section(self.section)
            self.section = None
            self.sections_changed()
            self.pick_section(None)

    def section_edge(self, edge, i=None, s=None):
        """Move a section's start or end to clip i: by default the picked section, the open clip
        (Ctrl+I / Ctrl+O); dragging a border on the timeline passes both. The section stays picked."""
        s = s or self.section
        i = self.cur if i is None else i
        if s is None or i is None:
            self.flash("Select a section first (Sections tab or its band on the timeline).")
            return
        self.day.set_edge(s, edge, i)
        self.sections_changed()
        self.pick_section(s)

    def sections_changed(self, rebuild=False):
        if rebuild or set(self.sections.rows) != {id(s) for s in self.day.sections}:
            self.sections.rebuild()
        else:
            self.sections.update_rows()
        self.clips.update_all()
        self.people.refresh()
        self.timeline.redraw()
        self.update_status()

    def tags_changed(self):
        """The categories or tags changed (Tag settings tab)."""
        self.day.recompose()
        self.sections.fill_categories()
        self.people.fill_filter_options()
        self.sections_changed()

    def update_status(self):
        clips = self.day.clips
        n = len(clips)
        tagged = sum(self.day.is_tagged(c.stem) for c in clips)
        timed = sum(1 for s in self.day.sec_of if s and clean(s["name"]))
        span = f"{hm(clips[0].start)}–{hm(clips[-1].end)}" if n else ""
        names = ", ".join(Path(f).name for f in self.folders) or "no folder (Folders tab)"
        self.status.set_label(f"{names}   ·   {n} clips {span}   ·   {timed} with a time tag   ·   "
                              f"{tagged} with people/tags")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        folders = [Path(a).expanduser().resolve() for a in argv]
        bad = [f for f in folders if not f.is_dir()]
        if bad:
            sys.exit(f"not a folder: {bad[0]}")
    else:
        folders = [Path(f) for f in Settings()["folders"] if Path(f).is_dir()] or dated_folders()[:1]
    return App(folders).run([])
