"""People tab: everyone tagged (and everyone in the directory), with their extra information.

The filter above the list works on the section tags of the clips each person is in: click a tag
once to require it (✓), again to exclude it (✕), again to clear it. Required tags of one category
are alternatives (popping OR hiphop); required tags of different categories must meet in the same
clip (top 8 AND popping). An excluded tag hides everyone in a clip with it. Only tags with at
least one tagged person are offered.

The fields (Instagram, phone, other names, ...) are set up under "Fields": name, type
(text, number, yes/no, one of a list, list of things), order. Everything saves as you type.
"""

from gi.repository import GLib, Gtk

from .model import clean, hms
from .people_db import TYPES
from .widgets import button, flowbox, label, margins

TYPE_KEYS = list(TYPES)


class Directory(Gtk.Paned):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.app = app
        self.db = app.people_db
        self.person = None
        self.per_person = {}

        left = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), 8)
        left.set_size_request(320, -1)
        self.search = Gtk.SearchEntry(placeholder_text="Search (names and other names)")
        self.search.connect("search-changed", lambda *_: (self.list.invalidate_filter(), self.update_count()))
        left.append(self.search)
        self.tag_filter = {}        # (category, tag) -> "include" | "exclude"
        self.filter_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        head = Gtk.Box(spacing=6)
        self.filter_count = label(css=("dim",), hexpand=True)
        head.append(self.filter_count)
        head.append(button("Clear", self.clear_filter, "Clear the tag filter"))
        fbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        fbox.append(head)
        fbox.append(Gtk.ScrolledWindow(child=self.filter_box, propagate_natural_height=True,
                                       max_content_height=260))
        left.append(Gtk.Expander(label="Filter by section tags", child=fbox, expanded=True))
        self.list = Gtk.ListBox()
        self.list.set_filter_func(self.keep)
        self.list.connect("row-activated", lambda _l, row: self.show_person(row.person))
        left.append(Gtk.ScrolledWindow(vexpand=True, child=self.list))
        add = Gtk.Box(spacing=6)
        self.new_name = Gtk.Entry(placeholder_text="New person", hexpand=True)
        self.new_name.connect("activate", lambda *_: self.add_person())
        add.append(self.new_name)
        add.append(button("Add", self.add_person))
        left.append(add)
        self.set_start_child(left)
        self.set_resize_start_child(False)

        right = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), 12)
        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right.append(self.form)
        right.append(Gtk.Separator())
        fields_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.fields_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        fields_box.append(self.fields_list)
        addf = Gtk.Box(spacing=6)
        self.new_field = Gtk.Entry(placeholder_text="New field, e.g. City", hexpand=True)
        self.new_field.connect("activate", lambda *_: self.add_field())
        addf.append(self.new_field)
        self.new_type = Gtk.DropDown.new_from_strings(list(TYPES.values()))
        addf.append(self.new_type)
        addf.append(button("Add field", self.add_field))
        fields_box.append(addf)
        exp = Gtk.Expander(label="Fields (what can be filled in for each person)", child=fields_box)
        right.append(exp)
        self.set_end_child(Gtk.ScrolledWindow(child=right, hexpand=True))
        self.fill_fields()
        self.refresh()

    # -- the list --
    def everyone(self):
        """{name: clips in the open folders}, for the tagged people and the directory."""
        counts = {}
        day = self.app.day
        for t in day.tags.values() if day else ():
            for p in t["people"]:
                counts[p] = counts.get(p, 0) + 1
        for n in self.db.people:
            counts.setdefault(n, 0)
        return counts

    def clip_tags(self):
        """{person: [set of (category, tag) of each of their clips]} for the open folders."""
        out, day = {}, self.app.day
        for i, c in enumerate(day.clips if day else ()):
            s = day.sec_of[i]
            tags = {(cat, t) for cat, ts in (s["tags"].items() if s else ()) for t in ts}
            for p in day.tags.get(c.stem, {}).get("people", []):
                out.setdefault(p, []).append(tags)
        return out

    def fill_filter(self):
        """Chips for every section tag that has at least one tagged person."""
        while child := self.filter_box.get_first_child():
            self.filter_box.remove(child)
        counts = {}
        for person, clips in self.per_person.items():
            for key in set().union(*clips):
                counts[key] = counts.get(key, 0) + 1
        self.tag_filter = {k: v for k, v in self.tag_filter.items() if k in counts}
        for cat in self.app.settings["categories"]:
            tags = [t for t in cat["tags"] if (cat["name"], t) in counts]
            tags += sorted(t for c, t in counts if c == cat["name"] and t not in cat["tags"])
            if not tags:
                continue
            self.filter_box.append(label(cat["name"], ("dim",)))
            fb = flowbox()
            for t in tags:
                key = (cat["name"], t)
                b = button(f"{t}  {counts[key]}", lambda k=key: self.cycle(k), "Click: require ✓ · exclude ✕ · off",
                           css=("chip",))
                b.key = key
                fb.append(b)
            self.filter_box.append(fb)
        self.paint_filter()

    def cycle(self, key):
        state = self.tag_filter.get(key)
        nxt = {None: "include", "include": "exclude", "exclude": None}[state]
        if nxt:
            self.tag_filter[key] = nxt
        else:
            self.tag_filter.pop(key, None)
        self.paint_filter()
        self.list.invalidate_filter()
        self.update_count()

    def clear_filter(self):
        self.tag_filter = {}
        self.paint_filter()
        self.list.invalidate_filter()
        self.update_count()

    def paint_filter(self):
        def walk(w):
            while w:
                if hasattr(w, "key"):
                    state = self.tag_filter.get(w.key)
                    for c in ("include", "exclude"):
                        (w.add_css_class if state == c else w.remove_css_class)(c)
                    t = w.key[1]
                    w.set_label({"include": f"✓ {t}", "exclude": f"✕ {t}"}.get(state, t))
                walk(w.get_first_child())
                w = w.get_next_sibling()
        walk(self.filter_box.get_first_child())

    def passes(self, person):
        clips = self.per_person.get(person, [])
        exc = {k for k, v in self.tag_filter.items() if v == "exclude"}
        if exc and any(c & exc for c in clips):
            return False
        inc = {}
        for (cat, t), v in self.tag_filter.items():
            if v == "include":
                inc.setdefault(cat, set()).add(t)
        if not inc:
            return True
        return any(all(any((cat, t) in c for t in ts) for cat, ts in inc.items()) for c in clips)

    def update_count(self):
        shown = sum(1 for n in self.everyone() if self.passes(n) and self.matches(n))
        self.filter_count.set_label(f"{shown} people shown" if self.tag_filter or self.search.get_text()
                                    else f"{len(self.everyone())} people")

    def refresh(self):
        self.per_person = self.clip_tags()
        self.fill_filter()
        self.list.remove_all()
        rows = {}
        for name, n in sorted(self.everyone().items(), key=lambda x: x[0].lower()):
            row = Gtk.ListBoxRow()
            row.person = name
            h = margins(Gtk.Box(spacing=8), 4)
            h.append(label(name, hexpand=True))
            info = self.db.info(name)
            h.append(label(("ⓘ " if info else "") + (f"{n} clips" if n else "not in these folders"), ("dim",)))
            row.set_child(h)
            self.list.append(row)
            rows[name] = row
        if self.person in rows:
            self.list.select_row(rows[self.person])
        self.show_person(self.person)
        self.update_count()

    def matches(self, name):
        q = clean(self.search.get_text()).lower()
        if not q:
            return True
        others = self.db.info(name).get("other_names") or []
        return any(q in clean(n).lower() for n in [name, *others])

    def keep(self, row):
        return self.matches(row.person) and self.passes(row.person)

    def add_person(self):
        name = self.app.canonical(self.new_name.get_text())
        if not name:
            return
        if name not in self.db.people:
            self.db.people[name] = {}
            self.db.save()
        self.new_name.set_text("")
        self.person = name
        self.refresh()

    # -- one person --
    def show_person(self, name):
        self.person = name
        while child := self.form.get_first_child():
            self.form.remove(child)
        if not name:
            self.form.append(label("Pick a person on the left.", ("dim",)))
            return
        head = Gtk.Box(spacing=6)
        rename = Gtk.Entry(text=name, hexpand=True)
        rename.add_css_class("title")
        head.append(rename)
        head.append(button("Rename", lambda: self.rename(name, rename.get_text()),
                           "Also renames them in every clip of the open folders"))
        self.form.append(head)
        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        for r, f in enumerate(self.db.fields):
            grid.attach(label(f["label"]), 0, r, 1, 1)
            grid.attach(self.editor(name, f), 1, r, 1, 1)
        self.form.append(grid)
        self.form.append(self.videos_of(name))
        self.form.append(button("Delete this person's information", lambda: self.forget(name),
                                "Their tags on the clips stay"))

    def videos_of(self, name):
        """The videos (of the open folders) this person is tagged in. Clicking one makes it the
        open clip of the Tagging tab."""
        day = self.app.day
        found = [i for i, c in enumerate(day.clips if day else ())
                 if name in day.tags.get(c.stem, {}).get("people", [])]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.append(label(f"Videos ({len(found)})" if found else "Videos: none in the open folders"))
        if not found:
            return box
        box.append(label("Click one to make it the open clip in the Tagging tab.", ("dim",)))
        lst = Gtk.ListBox()
        lst.add_css_class("boxed-list")
        for i in found:
            c, s = day.clips[i], day.sec_of[i]
            t = day.tags.get(c.stem, {})
            others = [p for p in t.get("people", []) if p != name]
            row = Gtk.ListBoxRow()
            row.index = i
            v = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), 3)
            v.append(label(f"{hms(c.start)}   {c.stem}   {c.duration:.0f}s"))
            parts = [(clean(s["name"]) or "(no tags)") if s else "no section"]
            if others:
                parts.append("with " + ", ".join(others))
            if t.get("additional"):
                parts.append(" ".join(f"[{a}]" for a in t["additional"]))
            v.append(label("  ·  ".join(parts), ("dim",)))
            row.set_child(v)
            lst.append(row)
            if i == self.app.cur:
                lst.select_row(row)
        lst.connect("row-activated", lambda _l, row: self.app.select(row.index))
        box.append(lst)
        return box

    def editor(self, name, f):
        key, value = f["key"], self.db.info(name).get(f["key"])
        save = lambda v: self.db.set_value(name, key, v)       # noqa: E731
        kind = f["type"]
        if kind == "yesno":
            w = Gtk.Switch(active=bool(value), halign=Gtk.Align.START)
            w.connect("notify::active", lambda s, _p: save(s.get_active() or None))
            return w
        if kind == "choice":
            opts = ["—"] + f.get("options", [])
            w = Gtk.DropDown.new_from_strings(opts)
            w.set_selected(opts.index(value) if value in opts else 0)
            w.connect("notify::selected", lambda d, _p: save(opts[d.get_selected()] if d.get_selected() else None))
            return w
        if kind == "list":
            return self.list_editor(name, key, value if isinstance(value, list) else
                                     ([str(value)] if value not in (None, "") else []))
        w = Gtk.Entry(text="" if value is None else str(value), hexpand=True)
        if kind == "number":
            w.set_input_purpose(Gtk.InputPurpose.NUMBER)

            def number(e):
                t = e.get_text().strip().replace(",", ".")
                try:
                    v = float(t) if t else None
                except ValueError:
                    e.add_css_class("error")
                    return
                e.remove_css_class("error")
                save(int(v) if v is not None and v.is_integer() else v)
            w.connect("changed", number)
        else:
            w.connect("changed", lambda e: save(e.get_text().strip() or None))
        return w

    def list_editor(self, name, key, items):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        fb = flowbox()
        box.append(fb)
        entry = Gtk.Entry(placeholder_text="Add one, Enter")
        box.append(entry)

        def draw():
            fb.remove_all()
            for it in items:
                fb.append(button(f"{it}  ✕", lambda it=it: (items.remove(it), commit()), css=("chip",)))

        def commit():
            self.db.set_value(name, key, list(items))
            draw()

        def add(*_):
            v = clean(entry.get_text())
            if v and v not in items:
                items.append(v)
                commit()
            entry.set_text("")
        entry.connect("activate", add)
        draw()
        return box

    def rename(self, old, new):
        new = clean(new)
        if not new or new == old:
            return
        n = self.app.day.rename_person(old, new) if self.app.day else 0
        self.db.rename(old, new)
        self.person = new
        self.app.people_changed()
        self.refresh()
        self.app.flash(f"renamed {old} → {new} in {n} clip(s)")

    def forget(self, name):
        self.db.delete(name)
        self.refresh()

    # -- the fields --
    def fill_fields(self):
        while child := self.fields_list.get_first_child():
            self.fields_list.remove(child)
        for f in self.db.fields:
            h = Gtk.Box(spacing=6)
            name = Gtk.Entry(text=f["label"], hexpand=True)
            name.connect("changed", lambda e, k=f["key"]: self.db.update_field(k, label=e.get_text()))
            h.append(name)
            kind = Gtk.DropDown.new_from_strings(list(TYPES.values()))
            kind.set_selected(TYPE_KEYS.index(f["type"]) if f["type"] in TYPE_KEYS else 0)
            kind.connect("notify::selected", lambda d, _p, k=f["key"]: self.field_type(k, TYPE_KEYS[d.get_selected()]))
            h.append(kind)
            opts = Gtk.Entry(text=", ".join(f.get("options", [])), placeholder_text="options, comma separated",
                             visible=f["type"] == "choice")
            opts.connect("changed", lambda e, k=f["key"]: self.db.update_field(
                k, options=[clean(o) for o in e.get_text().split(",") if clean(o)]))
            h.append(opts)
            h.append(button("↑", lambda k=f["key"]: self.move_field(k, -1), "Move up"))
            h.append(button("↓", lambda k=f["key"]: self.move_field(k, 1), "Move down"))
            h.append(button("✕", lambda k=f["key"]: self.remove_field(k),
                            "Remove the field (and what was filled in it)"))
            self.fields_list.append(h)

    def field_type(self, key, kind):
        self.db.update_field(key, type=kind)
        GLib.idle_add(lambda: (self.fill_fields(), self.show_person(self.person)) and False)

    def add_field(self):
        text = clean(self.new_field.get_text())
        if text:
            self.db.add_field(text, TYPE_KEYS[self.new_type.get_selected()])
            self.new_field.set_text("")
            self.fill_fields()
            self.show_person(self.person)

    def move_field(self, key, d):
        self.db.move_field(key, d)
        self.fill_fields()
        self.show_person(self.person)

    def remove_field(self, key):
        f = next(f for f in self.db.fields if f["key"] == key)
        used = sum(1 for p in self.db.people.values() if key in p)
        dialog = Gtk.AlertDialog(message=f"Remove the field “{f['label']}”?",
                                 detail=f"It is filled in for {used} person(s); that goes too." if used else "",
                                 buttons=["Cancel", "Remove"], cancel_button=0, default_button=0)

        def done(d, result):
            if d.choose_finish(result) == 1:
                self.db.remove_field(key)
                self.fill_fields()
                self.show_person(self.person)
        dialog.choose(self.app.win, None, done)
