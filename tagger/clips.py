"""The list of clips, in recording order, with what each one is tagged with."""

from gi.repository import Gtk, Pango

from .model import clean, hms
from .widgets import label, margins

FILTERS = ["All clips", "Without people / tags", "In the selected range", "Discarded"]


class Clips(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.app = app
        self.rows = {}
        margins(self, 4, ("top",))
        self.search = Gtk.SearchEntry(placeholder_text="Search people or section…")
        self.search.connect("search-changed", lambda *_: self.on_search())
        self.append(self.search)
        self.filter = Gtk.DropDown.new_from_strings(FILTERS)
        self.filter.connect("notify::selected", lambda *_: self.list.invalidate_filter())
        self.append(self.filter)
        self.query, self.alias_hits = "", set()
        self.list = Gtk.ListBox()
        self.list.set_filter_func(self.keep)
        self.list.connect("row-activated", lambda _l, row: app.select(row.index))
        self.append(Gtk.ScrolledWindow(vexpand=True, child=self.list))

    @property
    def day(self):
        return self.app.day

    def rebuild(self):
        self.list.remove_all()
        self.rows = {}
        for i, c in enumerate(self.day.clips):
            row = Gtk.ListBoxRow()
            row.index = i
            v = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), 3)
            v.append(label(f"{hms(c.start)}   {c.stem}   {c.duration:.0f}s"))
            row.tags = label(css=("dim",), ellipsize=Pango.EllipsizeMode.END)
            v.append(row.tags)
            row.set_child(v)
            self.list.append(row)
            self.rows[i] = row
            self.update(i)

    def update(self, i):
        row = self.rows.get(i)
        if not row:
            return
        t = self.day.tags.get(self.day.clips[i].stem, {})
        s = self.day.sec_of[i]
        parts = [(clean(s["name"]) or "(unnamed)") if s else "—",
                 ", ".join(t.get("people", [])) or "no people"]
        if t.get("additional"):
            parts.append(" ".join(f"[{a}]" for a in t["additional"]))
        row.tags.set_label("  ·  ".join(parts))

    def update_all(self):
        for i in self.rows:
            self.update(i)

    def show(self, i):
        self.list.invalidate_filter()
        row = self.rows.get(i)
        if row:
            self.list.select_row(row)

    def on_search(self):
        self.query = clean(self.search.get_text()).lower()
        # people whose other names match count too
        self.alias_hits = {n.lower() for a, n in self.app.people_db.aliases().items() if self.query in a} \
            if self.query else set()
        self.list.invalidate_filter()

    def found(self, i):
        """The search box: a person (or their other name), the section's name or tags, the file name."""
        q = self.query
        if not q:
            return True
        c, s = self.day.clips[i], self.day.sec_of[i]
        people = [p.lower() for p in self.day.tags.get(c.stem, {}).get("people", [])]
        words = people + [c.stem.lower()]
        if s:
            words += [clean(s["name"]).lower()] + [t.lower() for ts in s["tags"].values() for t in ts]
        return any(q in w for w in words) or bool(self.alias_hits & set(people))

    def keep(self, row):
        mode, i, app = self.filter.get_selected(), row.index, self.app
        if i >= len(self.day.clips) or not self.found(i):
            return False
        stem = self.day.clips[i].stem
        if mode == 1:
            return not self.day.is_tagged(stem) or i == app.cur
        if mode == 2:
            return bool(app.sel) and app.sel[0] <= i <= app.sel[1]
        if mode == 3:
            return "discarded" in self.day.tags.get(stem, {}).get("additional", [])
        return True
