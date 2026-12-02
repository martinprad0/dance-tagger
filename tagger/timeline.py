"""The timeline: the whole day from the first clip to the last, with the sections over it.

Click a clip to open it, Shift+click to select a range, click a section's band to pick it
(double-click or Ctrl+click: open its first clip). Drag the left or right border of a section's
band to move its start or end (like trimming a track in a video editor): it snaps to the clips,
takes clips from the neighbouring section when it grows into it, leaves clips without a section
when it shrinks.
Ctrl+wheel (and the zoom buttons) zoom around the open clip; the wheel alone scrolls.
"""

from gi.repository import Gdk, Gtk

from .config import PALETTE
from .model import clean, hm, hms

MARGIN = 40
BAND = (6, 30)          # y range of the section bands
CLIPS = (40, 80)        # y range of the clips
EDGE = 7                # px around a section's border that grab it


class Timeline(Gtk.ScrolledWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.pps = 0.2              # pixels per second
        self.drag = None            # {"s", "edge", "x0", "to"} while a section border is dragged
        self.pending = None         # scroll position to apply once the new width is laid out
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_min_content_height(150)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(-1, 150)
        self.area.set_draw_func(self.draw)
        self.set_child(self.area)
        self.get_hadjustment().connect("changed", self.on_adj_changed)

        click = Gtk.GestureClick()
        click.connect("pressed", self.on_click)
        self.area.add_controller(click)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.on_drag_begin)
        drag.connect("drag-update", self.on_drag_update)
        drag.connect("drag-end", self.on_drag_end)
        self.area.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self.on_hover)
        self.area.add_controller(motion)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        scroll.connect("scroll", self.on_scroll)
        self.add_controller(scroll)

    @property
    def day(self):
        return self.app.day

    # -- geometry --
    def span(self):
        c = self.day.clips
        return (c[0].start, max(x.end for x in c)) if c else (0, 1)

    def x_of(self, t):
        return MARGIN + (t - self.span()[0]) * self.pps

    def resize(self):
        a, b = self.span()
        self.area.set_content_width(int((b - a) * self.pps + 2 * MARGIN))
        self.area.queue_draw()

    def redraw(self):
        self.area.queue_draw()

    def fit(self):
        a, b = self.span()
        width = max(self.get_width(), 800)
        self.pps = max(0.01, (width - 2 * MARGIN) / max(b - a, 1))
        self.resize()

    def scroll_x(self):
        """Where the view is meant to be: the pending target while a zoom is being laid out
        (GTK clamps the real value to the old width until then), else the real value."""
        return self.pending if self.pending is not None else self.get_hadjustment().get_value()

    def zoom(self, factor):
        """Zoom keeping the open clip where it is on screen (in the middle when it is not visible).
        Works from the intended scroll position, so fast wheel steps don't drift."""
        adj = self.get_hadjustment()
        page = adj.get_page_size() or self.get_width() or 800
        cur = self.app.cur
        if cur is not None and self.day.clips:
            c = self.day.clips[cur]
            t = (c.start + c.end) / 2 - self.span()[0]
            view_x = MARGIN + t * self.pps - self.scroll_x()
            if not 0 <= view_x <= page:
                view_x = page / 2
        else:
            view_x = page / 2
            t = (self.scroll_x() + view_x - MARGIN) / self.pps
        self.pps = min(30.0, max(0.005, self.pps * factor))
        self.pending = max(0.0, t * self.pps + MARGIN - view_x)
        self.resize()
        adj.set_value(self.pending)
        if abs(adj.get_value() - self.pending) < 1:
            self.pending = None

    def on_adj_changed(self, adj):
        """The new width is laid out: now the target scroll position can be reached."""
        if self.pending is not None:
            adj.set_value(self.pending)
            # reached, or the new width is in and this is as close as it gets (end of the timeline)
            if abs(adj.get_value() - self.pending) < 1 or adj.get_upper() >= self.area.get_content_width() - 1:
                self.pending = None

    def show_clip(self, i):
        adj = self.get_hadjustment()
        x = self.x_of(self.day.clips[i].start)
        if not adj.get_value() + 30 < x < adj.get_value() + adj.get_page_size() - 30:
            adj.set_value(max(0, x - adj.get_page_size() / 2))

    def clip_at(self, x):
        best, dist = None, 6
        for i, c in enumerate(self.day.clips):
            a, b = self.x_of(c.start), max(self.x_of(c.end), self.x_of(c.start) + 3)
            d = 0 if a <= x <= b else min(abs(x - a), abs(x - b))
            if d < dist:
                best, dist = i, d
        return best

    def bounds(self, s, rng=None):
        """x of a section's left and right border."""
        i, j = rng or self.day.range_of(s)
        x0 = self.x_of(self.day.clips[i].start)
        return x0, max(self.x_of(self.day.clips[j].end), x0 + 3)

    def edge_at(self, x, y):
        """(section, "start"|"end") when (x, y) is on the border of a section's band."""
        if not BAND[0] - 2 <= y <= BAND[1] + 2:
            return None
        best, dist = None, EDGE + 1
        for s in self.day.sections:
            for edge, ex in zip(("start", "end"), self.bounds(s)):
                if abs(x - ex) < dist:
                    best, dist = (s, edge), abs(x - ex)
        return best

    def snap(self, s, edge, x):
        """The clip a dragged border lands on: the nearest clip start (or end), not past the other border."""
        clips = self.day.clips
        i, j = self.day.range_of(s)
        if edge == "start":
            k = min(range(len(clips)), key=lambda k: abs(self.x_of(clips[k].start) - x))
            return min(k, j)
        k = min(range(len(clips)), key=lambda k: abs(self.x_of(clips[k].end) - x))
        return max(k, i)

    # -- input --
    def on_hover(self, _ctrl, x, y):
        if self.drag is None:
            self.area.set_cursor_from_name("col-resize" if self.edge_at(x, y) else None)

    def on_drag_begin(self, gesture, x, y):
        hit = self.edge_at(x, y)
        if not hit:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        s, edge = hit
        i, j = self.day.range_of(s)
        self.drag = {"s": s, "edge": edge, "x0": x, "to": i if edge == "start" else j}

    def on_drag_update(self, _gesture, dx, _dy):
        d = self.drag
        if d:
            d["to"] = self.snap(d["s"], d["edge"], d["x0"] + dx)
            self.area.queue_draw()

    def on_drag_end(self, _gesture, _dx, _dy):
        d, self.drag = self.drag, None
        self.area.set_cursor_from_name(None)
        if not d or d["s"] not in self.day.sections:
            return
        i, j = self.day.range_of(d["s"])
        if d["to"] != (i if d["edge"] == "start" else j):
            self.app.section_edge(d["edge"], d["to"], d["s"])
        else:
            self.area.queue_draw()

    def on_click(self, gesture, n, x, y):
        if self.edge_at(x, y):
            return                                  # a border: that is a drag, not a click
        if BAND[0] <= y <= BAND[1]:
            for s in self.day.sections:
                i, j = self.day.range_of(s)
                if self.x_of(self.day.clips[i].start) <= x <= max(self.x_of(self.day.clips[j].end),
                                                                   self.x_of(self.day.clips[i].start) + 3):
                    if n >= 2 or gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
                        self.app.open_section(s)            # double-click / Ctrl+click: its first clip
                    else:
                        self.app.pick_section(None if s is self.app.section else s)
                    return
        i = self.clip_at(x)
        if i is not None:
            shift = gesture.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK
            self.app.select(i, extend=bool(shift))

    def on_scroll(self, ctrl, dx, dy):
        if ctrl.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
            if dy:
                self.zoom(1.25 ** -dy)
            return True
        self.pending = None
        adj = self.get_hadjustment()
        adj.set_value(adj.get_value() + (dx + dy) * 60)
        return True

    # -- drawing --
    @staticmethod
    def bar_color(t):
        """The bar under a clip: red unwanted, gray discarded, yellow misc, green with people."""
        flags = t.get("additional", [])
        if "unwanted" in flags:
            return (0.9, 0.2, 0.2)
        if "discarded" in flags:
            return (0.6, 0.6, 0.6)
        if "misc" in flags:
            return (0.95, 0.85, 0.2)
        if t.get("people") or flags:
            return (0.3, 0.9, 0.4)
        return None

    def draw(self, _area, cr, _w, h):
        cr.set_source_rgb(0.11, 0.11, 0.13)
        cr.paint()
        day, clips = self.day, self.day.clips
        if not clips:
            return
        a, b = self.span()
        step = next((s for s in (60, 300, 600, 900, 1800, 3600, 7200) if s * self.pps >= 70), 7200)
        cr.set_font_size(11)
        t = (int(a) // step + 1) * step
        while t <= b:
            x = self.x_of(t)
            cr.set_source_rgba(1, 1, 1, 0.12)
            cr.rectangle(x, 0, 1, h - 16)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.7)
            cr.move_to(x + 3, h - 4)
            cr.show_text(hm(t))
            t += step

        gap = self.app.settings["gap_min"] * 60
        for c, n in zip(clips, clips[1:]):
            if n.start - c.end >= gap:
                x0, x1 = self.x_of(c.end), self.x_of(n.start)
                cr.set_source_rgba(1, 1, 1, 0.04)
                cr.rectangle(x0, 0, x1 - x0, h - 16)
                cr.fill()
                if x1 - x0 > 46:
                    cr.set_source_rgba(1, 1, 1, 0.45)
                    cr.move_to((x0 + x1) / 2 - 18, 104)
                    cr.show_text(f"{(n.start - c.end) / 60:.0f} min")

        for s in day.sections:
            i, j = day.range_of(s)
            x0 = self.x_of(clips[i].start)
            wd = max(self.x_of(clips[j].end) - x0, 3)
            r, g, bl = PALETTE[s.get("color", 0) % len(PALETTE)]
            cr.set_source_rgba(r, g, bl, 0.85)
            cr.rectangle(x0, BAND[0], wd, BAND[1] - BAND[0])
            cr.fill()
            cr.set_source_rgba(r, g, bl, 0.12)
            cr.rectangle(x0, BAND[1], wd, 84)
            cr.fill()
            if s is self.app.section:
                cr.set_source_rgb(1, 1, 1)
                cr.set_line_width(2)
                cr.rectangle(x0 - 1, BAND[0] - 1, wd + 2, BAND[1] - BAND[0] + 2)
                cr.stroke()
            cr.save()
            cr.rectangle(x0, BAND[0], wd, BAND[1] - BAND[0])
            cr.clip()
            cr.set_source_rgb(0.05, 0.05, 0.05)
            cr.set_font_size(12)
            cr.move_to(x0 + 4, BAND[1] - 8)
            cr.show_text(clean(s["name"]) or "(unnamed)")
            cr.restore()

        sel = self.app.sel
        for i, c in enumerate(clips):
            x0 = self.x_of(c.start)
            wd = max(self.x_of(c.end) - x0, 3)
            t = day.tags.get(c.stem, {})
            flags = t.get("additional", [])
            s = day.sec_of[i]
            if "discarded" in flags:
                cr.set_source_rgb(0.25, 0.25, 0.25)
            elif s:
                r, g, bl = PALETTE[s.get("color", 0) % len(PALETTE)]
                cr.set_source_rgb(r * 0.75, g * 0.75, bl * 0.75)
            else:
                cr.set_source_rgb(0.55, 0.55, 0.6)
            cr.rectangle(x0, CLIPS[0], wd, CLIPS[1] - CLIPS[0])
            cr.fill()
            bar = self.bar_color(t)            # tagged: a coloured bar under the clip
            if bar:
                cr.set_source_rgb(*bar)
                cr.rectangle(x0, CLIPS[1] + 3, wd, 5)
                cr.fill()
            if sel and sel[0] <= i <= sel[1]:
                cr.set_source_rgba(1, 1, 1, 0.35)
                cr.rectangle(x0, CLIPS[0] - 4, wd, CLIPS[1] - CLIPS[0] + 8)
                cr.fill()
            if i == self.app.cur:
                cr.set_source_rgb(1, 0.9, 0.2)
                cr.set_line_width(2)
                cr.rectangle(x0 - 1, CLIPS[0] - 3, wd + 2, CLIPS[1] - CLIPS[0] + 6)
                cr.stroke()

        if self.drag:                              # a border being dragged: where it would land
            d = self.drag
            i, j = day.range_of(d["s"])
            rng = (d["to"], j) if d["edge"] == "start" else (i, d["to"])
            x0, x1 = self.bounds(d["s"], rng)
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.rectangle(x0, BAND[0], x1 - x0, CLIPS[1] - BAND[0])
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(2)
            cr.set_dash([5, 3])
            cr.rectangle(x0, BAND[0], x1 - x0, CLIPS[1] - BAND[0])
            cr.stroke()
            cr.set_dash([])
            ex = x0 if d["edge"] == "start" else x1
            cr.rectangle(ex - 1, 0, 2, h - 16)
            cr.fill()
            t = clips[rng[0]].start if d["edge"] == "start" else clips[rng[1]].end
            cr.set_font_size(12)
            text = f"{hms(t)} · {rng[1] - rng[0] + 1} clips"
            cr.move_to(ex + 5 if d["edge"] == "start" else ex - 8 - cr.text_extents(text).width, CLIPS[1] + 22)
            cr.show_text(text)
