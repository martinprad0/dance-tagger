"""Tagging the open clip: its people (one box per person) and the additional tags.

    Enter         save, next clip            Shift+Enter or "+"   a box for one more person
    Tab           complete the first suggestion
    Backspace     in an empty box: remove that box
    Ctrl+R        same people as 2 clips ago (battles go in turns)

The panel is tied to the clip it shows (`self.shown`, a file stem), not to a position in the
list: clips arriving from an import re-sort the list, and the boxes must never be saved onto
another clip.

"Filter autocomplete" limits the suggestions to people already tagged in clips of the same
section (or with the same tag of one category, e.g. same Style).
"""

from gi.repository import Gdk, GLib, Gtk

from .config import FLAGS, TAG_DIR
from .model import clean, hms
from .widgets import button, flowbox, label, margins


class People(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.app = app
        self.settings = app.settings
        self.shown = None           # stem of the clip the boxes belong to
        self.rows = []              # [(row box, entry, plus button)]
        self.active = None          # the entry the suggestions are for
        self.building = False
        self.set_size_request(420, -1)
        margins(self, 6, ("top", "start", "end"))

        self.title = label(css=("title",))
        self.info = label(css=("dim",), wrap=True)
        self.append(self.title)
        self.append(self.info)
        self.append(label("People"))
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.append(self.rows_box)
        self.append(label("Enter: save + next clip · Shift+Enter or +: one more person · "
                          "Tab: complete · click a name to use it", ("dim",), wrap=True))
        filt = Gtk.Box(spacing=6)
        self.filter_check = Gtk.CheckButton(label="Filter autocomplete", active=self.settings["filter_people"],
                                            tooltip_text="Only suggest people already tagged in clips with "
                                                         "the same section / tag")
        self.filter_check.connect("toggled", lambda w: (self.settings.set("filter_people", w.get_active()),
                                                        self.refresh_suggestions()))
        filt.append(self.filter_check)
        self.filter_by = Gtk.DropDown()
        self.filter_by.connect("notify::selected", self.on_filter_by)
        filt.append(self.filter_by)
        self.append(filt)
        self.filter_note = label(css=("dim",), wrap=True)
        self.append(self.filter_note)
        self.suggest = flowbox()
        self.append(Gtk.ScrolledWindow(vexpand=True, min_content_height=120, child=self.suggest))

        row = Gtk.Box(spacing=6, homogeneous=True)
        row.append(button("Same as 2 clips ago", self.same_as_2_ago,
                          "Ctrl+R: the people of the clip before the previous one (battles go in turns)"))
        row.append(button("Reset", self.reset, "Clear this clip's people and additional tags"))
        self.append(row)

        self.append(label("Additional"))
        grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
        self.flag_btns = {}
        for n, (flag, text, icon, accel) in enumerate(FLAGS):
            b = Gtk.ToggleButton()
            content = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
            ic = Gtk.Label(label=icon)
            ic.add_css_class("icon")
            content.append(ic)
            content.append(Gtk.Label(label=f"{text}  ({accel.replace('<Control>', 'Ctrl+').upper()})"
                                     .replace("CTRL", "Ctrl")))
            b.set_child(content)
            b.add_css_class("flag")
            b.add_css_class(flag)
            b.set_focus_on_click(False)
            b.connect("toggled", lambda w, f=flag: self.on_flag(f, w.get_active()))
            self.flag_btns[flag] = b
            grid.attach(b, n % 2, n // 2, 1, 1)
        self.append(grid)
        self.saved = label(css=("dim",), wrap=True)
        self.append(self.saved)
        self.fill_filter_options()

    @property
    def day(self):
        return self.app.day

    def stem(self):
        return self.shown if self.shown in self.day.pos else None

    def index(self):
        return self.day.pos.get(self.shown)

    # -- the person boxes --
    def show_clip(self):
        """Fill the panel for the clip that just opened (app.cur)."""
        self.building = True
        while self.rows:
            self.rows_box.remove(self.rows.pop()[0])
        cur = self.app.cur
        self.shown = self.day.clips[cur].stem if cur is not None and self.day.clips else None
        people = self.day.tags.get(self.shown, {}).get("people", []) if self.shown else []
        for p in people or [""]:
            self.add_row(p, focus=False)
        self.building = False
        self.refresh()
        self.focus()

    def add_row(self, text="", focus=True):
        h = Gtk.Box(spacing=4)
        e = Gtk.Entry(text=text, hexpand=True, placeholder_text="Name…")
        plus = button("+", self.more, "One more person (Shift+Enter)")
        e.connect("activate", lambda *_: self.on_enter())
        e.connect("changed", lambda w: self.on_changed(w))
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key, e)
        e.add_controller(keys)
        foc = Gtk.EventControllerFocus()
        foc.connect("enter", lambda *_: self.set_active(e))
        foc.connect("leave", lambda *_: self.commit())
        e.add_controller(foc)
        h.append(e)
        h.append(plus)
        self.rows_box.append(h)
        self.rows.append((h, e, plus))
        for _h, _e, p in self.rows:
            p.set_visible(p is plus)            # "+" only next to the last box
        if focus:
            self.set_active(e)
            e.grab_focus()

    def remove_row(self, e):
        k = next(i for i, r in enumerate(self.rows) if r[1] is e)
        h = self.rows.pop(k)[0]
        self.building = True
        self.rows_box.remove(h)
        self.building = False
        self.rows[-1][2].set_visible(True)
        prev = self.rows[max(0, k - 1)][1]
        self.set_active(prev)
        prev.grab_focus()
        prev.set_position(-1)
        self.commit()

    def focus(self):
        if self.rows:
            e = next((r[1] for r in self.rows if not r[1].get_text()), self.rows[-1][1])
            self.set_active(e)
            e.grab_focus()
            e.set_position(-1)

    def set_active(self, e):
        if self.active is not e:
            self.active = e
            self.refresh_suggestions()

    def more(self):
        self.commit()
        empty = next((r[1] for r in self.rows if not clean(r[1].get_text())), None)
        if empty:
            empty.grab_focus()
        else:
            self.add_row()

    def names(self):
        out = []
        for _h, e, _p in self.rows:
            n = self.app.canonical(e.get_text())
            if n and n.lower() not in (x.lower() for x in out):
                out.append(n)
        return out

    def commit(self):
        """Save what the boxes hold onto the clip they belong to, if it changed."""
        stem = self.stem()
        if self.building or stem is None:
            return
        new = self.names()
        people = self.day.tag(stem)["people"]
        if new != people:
            people[:] = new
            self.app.changed(stem)

    def set_people(self, names):
        stem = self.stem()
        if stem is None:
            return
        self.day.tag(stem)["people"][:] = names
        self.app.changed(stem)
        self.show_clip()

    # -- keys --
    def on_enter(self):
        self.commit()
        self.app.step(1)

    def on_key(self, _ctrl, keyval, _code, state, e):
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.SHIFT_MASK:
            self.more()
            return True
        if keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            s = self.suggestions()
            if s and e.get_text().strip():
                e.set_text(s[0])
                e.set_position(-1)
                self.commit()
            return True
        if keyval == Gdk.KEY_BackSpace and not e.get_text() and len(self.rows) > 1:
            self.remove_row(e)
            return True
        return False

    def on_changed(self, e):
        if not self.building:
            self.set_active(e)
            self.refresh_suggestions()

    # -- suggestions --
    def fill_filter_options(self):
        """"same section" + "same <category>" for every category (after the categories change)."""
        self.filter_keys = [""] + [c["name"] for c in self.settings["categories"]]
        self.building = True
        self.filter_by.set_model(Gtk.StringList.new(["same section"] + [f"same {c}" for c in self.filter_keys[1:]]))
        by = self.settings["filter_by"]
        self.filter_by.set_selected(self.filter_keys.index(by) if by in self.filter_keys else 0)
        self.building = False

    def on_filter_by(self, *_):
        if not self.building:
            self.settings.set("filter_by", self.filter_keys[self.filter_by.get_selected()])
            self.refresh_suggestions()

    def allowed(self):
        """Lower-case names allowed by "Filter autocomplete", or None when it doesn't apply."""
        i = self.index()
        if not self.settings["filter_people"] or i is None or self.day.sec_of[i] is None:
            self.filter_note.set_label("")
            return None
        s, by = self.day.sec_of[i], self.settings["filter_by"]
        if by and s["tags"].get(by):
            want = set(s["tags"][by])
            match = lambda o: o is not None and want & set(o["tags"].get(by, []))  # noqa: E731
            what = f"{by}: {', '.join(s['tags'][by])}"
        elif clean(s["name"]):
            match = lambda o: o is not None and clean(o["name"]) == clean(s["name"])  # noqa: E731
            what = clean(s["name"])
        else:
            self.filter_note.set_label("")
            return None
        names = set()
        for k, c in enumerate(self.day.clips):
            if k != i and match(self.day.sec_of[k]):
                names |= {p.lower() for p in self.day.tags.get(c.stem, {}).get("people", [])}
        self.filter_note.set_label(f"suggesting the {len(names)} people of “{what}”")
        return names

    def suggestions(self):
        """Names matching the active box (also by their other names): names in nearby clips
        first, then the most used. Everyone in the people directory is a candidate too."""
        cur = self.index()
        typed = clean(self.active.get_text()).lower() if self.active else ""
        taken = {clean(r[1].get_text()).lower() for r in self.rows if r[1] is not self.active}
        near = {}
        if cur is not None:
            for k in range(max(0, cur - 4), min(len(self.day.clips), cur + 5)):
                if k != cur:
                    for p in self.day.tags.get(self.day.clips[k].stem, {}).get("people", []):
                        near[p.lower()] = min(near.get(p.lower(), 99), abs(k - cur))
        names = {k: (n, c) for k, (n, c) in self.day.known.items()}
        for n in self.app.people_db.people:
            names.setdefault(n.lower(), (n, 0))
        also = {}
        for alias, n in self.app.people_db.aliases().items():
            also.setdefault(n.lower(), []).append(alias)
        allowed = self.allowed()
        out = []
        for key, (name, count) in names.items():
            if key in taken or key == typed or (allowed is not None and key not in allowed):
                continue
            keys = [key] + also.get(key, [])
            if typed and not any(typed in k for k in keys):
                continue
            first = 0 if not typed or any(k.startswith(typed) for k in keys) else 1
            out.append((first, near.get(key, 99), -count, key, name))
        out.sort()
        return [o[-1] for o in out[:40]]

    def refresh_suggestions(self):
        self.suggest.remove_all()
        for name in self.suggestions():
            self.suggest.append(button(name, lambda n=name: self.use(n), css=("chip",)))

    def use(self, name):
        e = self.active or (self.rows[-1][1] if self.rows else None)
        if e is None:
            return
        e.set_text(name)
        self.commit()
        e.grab_focus()
        e.set_position(-1)

    # -- the rest --
    def same_as_2_ago(self):
        i = self.index()
        if i is None or i < 2:
            self.saved.set_label("There is no clip 2 before this one.")
            return
        self.set_people(list(self.day.tags.get(self.day.clips[i - 2].stem, {}).get("people", [])))

    def reset(self):
        stem = self.stem()
        if stem is None:
            return
        t = self.day.tag(stem)
        t["people"].clear()
        t["additional"].clear()
        self.app.changed(stem)
        self.show_clip()

    def toggle_flag(self, flag):
        b = self.flag_btns[flag]
        b.set_active(not b.get_active())

    def on_flag(self, flag, active):
        stem = self.stem()
        if self.building or stem is None:
            return
        add = self.day.tag(stem)["additional"]
        if active and flag not in add:
            add.append(flag)
        elif not active and flag in add:
            add.remove(flag)
        self.app.changed(stem)
        GLib.idle_add(lambda: self.focus() and False)

    def refresh(self):
        """Labels, flags and suggestions for the shown clip (the boxes stay as they are)."""
        i = self.index()
        if i is None:
            self.title.set_label("No clip")
            return
        c, s = self.day.clips[i], self.day.sec_of[i]
        self.title.set_label(f"{c.stem}   {hms(c.start)}")
        self.info.set_label(f"{i + 1}/{len(self.day.clips)} · {c.duration:.0f} s · section: "
                            f"{(clean(s['name']) or '(unnamed)') if s else '—'}")
        flags = self.day.tags.get(c.stem, {}).get("additional", [])
        was, self.building = self.building, True
        for flag, b in self.flag_btns.items():
            b.set_active(flag in flags)
        self.building = was
        self.refresh_suggestions()

    def show_saved(self, stem):
        self.saved.set_label(f"saved {hms(GLib.get_real_time() / 1e6)} → {TAG_DIR}/{stem}.json")
