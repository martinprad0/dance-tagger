"""The sections of the event (the "time" tag), e.g. Round: top 8 + Style: popping = "top 8 popping".

Select clips on the timeline (click, Shift+click), "New section": it starts without tags and
selected; the tags of each category name it. Click a section to select it, again to unselect;
double-click or Ctrl+click opens its first clip. Ctrl+I / Ctrl+O: it starts / ends at the open clip.
The categories and their tags are set up in the "Tag settings" tab.
"""

from gi.repository import Gdk, Gtk

from .config import PALETTE
from .model import clean, hms
from .widgets import button, flowbox, label, margins


class Sections(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.app = app
        self.settings = app.settings
        self.updating = False
        self.rows = {}              # id(section) -> row
        self.chips = {}             # (category, tag) -> toggle button
        margins(self, 6)

        self.append(label("On the timeline click the first clip, Shift+click the last one, then "
                          "“New section” (bottom). Click a section to select it, again to unselect; "
                          "double-click or Ctrl+click opens its first clip.", ("dim",), wrap=True))
        self.sel_label = label()
        self.append(self.sel_label)

        head = Gtk.Box(spacing=6)
        self.picked_name = label(css=("title",), hexpand=True)
        head.append(self.picked_name)
        head.append(button("Edit tags…", lambda: app.show_page("tags"), "Categories and tags: Tag settings tab"))
        self.append(head)
        self.cats_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.append(Gtk.ScrolledWindow(child=self.cats_box, min_content_height=160,
                                       propagate_natural_height=True, max_content_height=330))

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.append(Gtk.ScrolledWindow(vexpand=True, child=self.list))

        bottom = Gtk.Box(spacing=6, homogeneous=True)
        bottom.append(button("New section", app.new_section, "From the clips selected on the timeline"))
        self.delete_btn = button("Delete section", app.delete_section)
        bottom.append(self.delete_btn)
        self.append(bottom)
        self.fill_categories()

    @property
    def day(self):
        return self.app.day

    # -- the tags of the selected section --
    def fill_categories(self):
        """One row of tag chips per category (after the categories change)."""
        while child := self.cats_box.get_first_child():
            self.cats_box.remove(child)
        self.chips = {}
        for cat in self.settings["categories"]:
            self.cats_box.append(label(cat["name"] + ("  (several)" if cat["multiple"] else ""), ("dim",)))
            fb = flowbox()
            for tag in cat["tags"]:
                b = button(tag, css=("chip",), toggle=True)
                b.connect("toggled", lambda w, c=cat["name"], t=tag: self.on_chip(c, t, w.get_active()))
                self.chips[(cat["name"], tag)] = b
                fb.append(b)
            self.cats_box.append(fb)
        self.show_picked()

    def on_chip(self, cat, tag, active):
        s = self.app.section
        if self.updating:
            return
        if s is None:
            self.show_picked()
            return
        tags = {c: list(v) for c, v in s["tags"].items()}
        chosen = tags.setdefault(cat, [])
        multiple = (self.settings.category(cat) or {}).get("multiple")
        if active:
            if not multiple:
                chosen.clear()
            if tag not in chosen:
                chosen.append(tag)
        elif tag in chosen:
            chosen.remove(tag)
        self.day.set_tags(s, tags)
        self.app.sections_changed()
        self.show_picked()

    def show_picked(self):
        """The chips show the selected section's tags; without one they are off and blank."""
        s = self.app.section
        self.updating = True
        self.picked_name.set_label((clean(s["name"]) or "(no tags yet: pick them below)") if s
                                   else "No section selected")
        for (cat, tag), b in self.chips.items():
            b.set_active(bool(s) and tag in s["tags"].get(cat, []))
            b.set_sensitive(s is not None)
        self.updating = False
        self.delete_btn.set_sensitive(s is not None)
        if self.rows:
            self.update_rows()

    def show_selection(self, text):
        self.sel_label.set_label(text)

    # -- the list --
    def rebuild(self):
        self.list.remove_all()
        self.rows = {}
        for s in self.day.sections:
            row = Gtk.ListBoxRow(activatable=False)
            row.section = s
            v = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), 3)
            h = Gtk.Box(spacing=8)
            sw = Gtk.DrawingArea()
            sw.set_size_request(14, 30)
            rgb = PALETTE[s.get("color", 0) % len(PALETTE)]
            sw.set_draw_func(lambda _a, cr, _w, _h, rgb=rgb: (cr.set_source_rgb(*rgb), cr.paint()))
            h.append(sw)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            row.name_lbl = label()
            row.info_lbl = label(css=("dim",))
            texts.append(row.name_lbl)
            texts.append(row.info_lbl)
            h.append(texts)
            click = Gtk.GestureClick()
            click.connect("pressed", self.on_row_click, s)
            h.add_controller(click)
            v.append(h)
            edges = Gtk.Box(spacing=6, homogeneous=True)
            edges.append(button("Start here  (Ctrl+I)", lambda: self.app.section_edge("start"),
                                "The section starts at the open clip"))
            edges.append(button("End here  (Ctrl+O)", lambda: self.app.section_edge("end"),
                                "The section ends at the open clip"))
            row.revealer = Gtk.Revealer(child=edges)
            v.append(row.revealer)
            row.set_child(v)
            self.list.append(row)
            self.rows[id(s)] = row
        self.update_rows()

    def on_row_click(self, gesture, n, _x, _y, s):
        ctrl = gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK
        if n >= 2 or ctrl:
            self.app.open_section(s)
        else:
            self.app.pick_section(None if s is self.app.section else s)

    def update_rows(self):
        c = self.day.clips
        for s in self.day.sections:
            row = self.rows.get(id(s))
            if row is None:
                continue
            i, j = self.day.range_of(s)
            row.name_lbl.set_label(clean(s["name"]) or "(no tags)")
            row.info_lbl.set_label(f"{hms(c[i].start)} – {hms(c[j].end)}  ·  {j - i + 1} clips")
            picked = s is self.app.section
            row.revealer.set_reveal_child(picked)
            (row.add_css_class if picked else row.remove_css_class)("picked")
