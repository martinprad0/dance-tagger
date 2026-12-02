"""Tag settings tab: the categories of section tags and the tags in each.

Drag a category by its ⠿ handle to reorder; drag a tag onto another tag (any category) to move it
there, or onto a category to put it last. Click a tag to rename it, move it left/right (◀ ▶) or
delete it. A section's name is
its tags in this order: category by category, tag by tag.
"""

from gi.repository import Gdk, GObject, Gtk

from .model import clean
from .widgets import button, flowbox, label, margins


def drag_source(widget, payload, icon_widget=None):
    src = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
    # capture: a button (the tag chips) would otherwise take the press and the drag never starts
    src.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    src.connect("prepare", lambda _s, _x, _y: Gdk.ContentProvider.new_for_value(
        GObject.Value(GObject.TYPE_STRING, payload)))
    src.connect("drag-begin", lambda s, _d: s.set_icon(Gtk.WidgetPaintable.new(icon_widget or widget), 0, 0))
    widget.add_controller(src)


def drop_target(widget, cb):
    t = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
    t.connect("drop", lambda _t, value, _x, _y: bool(cb(value)) or True)
    widget.add_controller(t)


class TagSettings(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.app = app
        self.settings = app.settings
        margins(self, 16)
        self.set_size_request(760, -1)
        self.set_halign(Gtk.Align.CENTER)
        self.append(label("Section tags", ("title",)))
        self.append(label("A section is named by one tag per category, in this order (e.g. Round “top 8” + "
                          "Style “popping” = “top 8 popping”). Drag ⠿ to reorder categories, drag tags to "
                          "reorder or move them, click a tag to rename or delete it.", ("dim",), wrap=True))
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.append(Gtk.ScrolledWindow(vexpand=True, child=self.list))
        add = Gtk.Box(spacing=6)
        self.new_cat = Gtk.Entry(placeholder_text="New category, e.g. Type", hexpand=True)
        self.new_cat.connect("activate", lambda *_: self.add_category())
        add.append(self.new_cat)
        add.append(button("Add category", self.add_category))
        self.append(add)
        self.fill()

    @property
    def cats(self):
        return self.settings["categories"]

    def fill(self):
        self.list.remove_all()
        for cat in self.cats:
            name = cat["name"]
            row = Gtk.ListBoxRow(activatable=False)
            v = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), 8)
            h = Gtk.Box(spacing=8)
            handle = Gtk.Label(label="⠿", tooltip_text="Drag to reorder")
            handle.add_css_class("title")
            handle.set_cursor(Gdk.Cursor.new_from_name("grab"))
            drag_source(handle, f"cat\t{name}", row)
            h.append(handle)
            entry = Gtk.Entry(text=name, hexpand=True, tooltip_text="Rename: type and press Enter")
            entry.connect("activate", lambda e, n=name: self.rename_category(n, e.get_text()))
            h.append(entry)
            several = Gtk.CheckButton(label="several per section", active=cat["multiple"])
            several.connect("toggled", lambda w, n=name: self.set_multiple(n, w.get_active()))
            h.append(several)
            h.append(button("✕", lambda n=name: self.delete_category(n), "Delete the category"))
            v.append(h)
            fb = flowbox()
            for tag in cat["tags"]:
                fb.append(self.tag_chip(name, tag))
            v.append(fb)
            new_tag = Gtk.Entry(placeholder_text=f"New tag in {name}, Enter")
            new_tag.connect("activate", lambda e, n=name: self.add_tag(n, e))
            v.append(new_tag)
            row.set_child(v)
            drop_target(row, lambda value, n=name: self.dropped_on_category(value, n))
            self.list.append(row)

    def tag_chip(self, cat, tag):
        b = Gtk.MenuButton(label=tag, tooltip_text="Click: rename or delete · drag: move")
        b.add_css_class("chip")
        pop_box = margins(Gtk.Box(spacing=6), 6)
        entry = Gtk.Entry(text=tag)
        pop = Gtk.Popover(child=pop_box)
        entry.connect("activate", lambda e: (pop.popdown(), self.rename_tag(cat, tag, e.get_text())))
        pop_box.append(entry)
        pop_box.append(button("Rename", lambda: (pop.popdown(), self.rename_tag(cat, tag, entry.get_text()))))
        pop_box.append(button("◀", lambda: (pop.popdown(), self.shift_tag(cat, tag, -1)), "Move left"))
        pop_box.append(button("▶", lambda: (pop.popdown(), self.shift_tag(cat, tag, 1)), "Move right"))
        pop_box.append(button("Delete", lambda: (pop.popdown(), self.delete_tag(cat, tag))))
        b.set_popover(pop)
        drag_source(b, f"tag\t{cat}\t{tag}")
        drop_target(b, lambda value: self.dropped_on_tag(value, cat, tag))
        return b

    # -- changes; every one also updates the sections that use the tags --
    def changed(self, edit_sections=None):
        if edit_sections and self.app.day:
            for s in self.app.day.sections + self.app.day.hidden:
                edit_sections(s["tags"])
                s["tags"] = {c: v for c, v in s["tags"].items() if v}
        self.settings.save()
        self.app.tags_changed()
        self.fill()

    def used(self, cat, tag=None):
        day = self.app.day
        return sum(1 for s in (day.sections + day.hidden if day else [])
                   if (tag in s["tags"].get(cat, []) if tag else cat in s["tags"]))

    def confirm(self, message, detail, action):
        dialog = Gtk.AlertDialog(message=message, detail=detail, buttons=["Cancel", "Delete"],
                                 cancel_button=0, default_button=0)
        dialog.choose(self.app.win, None, lambda d, r: d.choose_finish(r) == 1 and action())

    def add_category(self):
        name = clean(self.new_cat.get_text())
        if name and not self.settings.category(name):
            self.cats.append({"name": name, "multiple": False, "tags": []})
            self.new_cat.set_text("")
            self.changed()

    def rename_category(self, old, new):
        new = clean(new)
        if not new or new == old or self.settings.category(new):
            return
        self.settings.category(old)["name"] = new
        self.changed(lambda tags: old in tags and tags.__setitem__(new, tags.pop(old)))

    def set_multiple(self, name, on):
        self.settings.category(name)["multiple"] = on
        self.changed()

    def delete_category(self, name):
        def go():
            self.settings["categories"] = [c for c in self.cats if c["name"] != name]
            self.changed(lambda tags: tags.pop(name, None))
        n = self.used(name)
        if n:
            self.confirm(f"Delete the category “{name}”?",
                         f"{n} section(s) use it; they lose these tags.", go)
        else:
            go()

    def add_tag(self, cat, entry):
        tag = clean(entry.get_text())
        c = self.settings.category(cat)
        if tag and tag not in c["tags"]:
            c["tags"].append(tag)
            self.changed()

    def rename_tag(self, cat, old, new):
        new = clean(new)
        c = self.settings.category(cat)
        if not new or new == old or new in c["tags"]:
            return
        c["tags"][c["tags"].index(old)] = new
        self.changed(lambda tags: cat in tags and tags.__setitem__(
            cat, [new if t == old else t for t in tags[cat]]))

    def shift_tag(self, cat, tag, d):
        tags = self.settings.category(cat)["tags"]
        i = tags.index(tag)
        j = max(0, min(len(tags) - 1, i + d))
        tags.insert(j, tags.pop(i))
        self.changed()

    def delete_tag(self, cat, tag):
        def go():
            c = self.settings.category(cat)
            c["tags"].remove(tag)
            self.changed(lambda tags: cat in tags and tags.__setitem__(cat, [t for t in tags[cat] if t != tag]))
        n = self.used(cat, tag)
        if n:
            self.confirm(f"Delete the tag “{tag}”?", f"{n} section(s) use it; they lose it.", go)
        else:
            go()

    # -- drag and drop --
    def dropped_on_category(self, value, target):
        kind, *rest = value.split("\t")
        if kind == "cat":
            self.move_category(rest[0], target)
        elif kind == "tag":
            self.move_tag(rest[0], rest[1], target, None)

    def dropped_on_tag(self, value, cat, tag):
        kind, *rest = value.split("\t")
        if kind == "tag":
            self.move_tag(rest[0], rest[1], cat, tag)
        elif kind == "cat":
            self.move_category(rest[0], cat)

    def move_category(self, name, before):
        """Moving down lands after the target, moving up before it."""
        if name == before:
            return
        names = [c["name"] for c in self.cats]
        c = self.cats.pop(names.index(name))
        self.cats.insert(names.index(before), c)
        self.changed()

    def move_tag(self, from_cat, tag, to_cat, before):
        if (from_cat, tag) == (to_cat, before):
            return
        src, dst = self.settings.category(from_cat), self.settings.category(to_cat)
        if tag not in src["tags"] or (from_cat != to_cat and tag in dst["tags"]):
            return
        i = src["tags"].index(tag)
        src["tags"].remove(tag)
        if before is None:
            dst["tags"].append(tag)
        else:
            j = dst["tags"].index(before)
            dst["tags"].insert(j + 1 if from_cat == to_cat and i <= j else j, tag)

        def move(tags):
            if from_cat != to_cat and tag in tags.get(from_cat, []):
                tags[from_cat].remove(tag)
                tags.setdefault(to_cat, []).append(tag)
        self.changed(move)
