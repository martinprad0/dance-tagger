"""Small shared widgets and the style sheet."""

from gi.repository import Gdk, Gtk

CSS = b"""
.chip { padding: 2px 10px; min-height: 0; border-radius: 12px; }
.chip:checked { background: #e67e22; color: black; }
.remove-mode .chip { background: alpha(#c0392b, 0.45); }
.flag { padding: 6px; }
.flag:checked { background: #27ae60; color: white; }
.flag.discarded:checked { background: #7f8c8d; }
.flag.misc:checked { background: #c9a90b; color: black; }
.flag.unwanted:checked { background: #c0392b; }
.flag.group:checked { background: #2471a3; }
.flag .icon { font-size: 18px; }
.title { font-size: 18px; font-weight: bold; }
.dim { opacity: 0.65; }
.picked { background: alpha(#e67e22, 0.25); }
.include { background: #27ae60; color: white; }
.exclude { background: #c0392b; color: white; text-decoration: line-through; }
.menu-btn { background: alpha(black, 0.55); color: white; font-weight: bold; min-width: 34px; }
"""


def install_css():
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def button(label, cb=None, tip=None, css=(), toggle=False):
    b = (Gtk.ToggleButton if toggle else Gtk.Button)(label=label)
    if tip:
        b.set_tooltip_text(tip)
    for c in css:
        b.add_css_class(c)
    b.set_focus_on_click(False)
    if cb:
        b.connect("clicked", lambda *_: cb())
    return b


def flowbox():
    f = Gtk.FlowBox()
    f.set_selection_mode(Gtk.SelectionMode.NONE)
    f.set_max_children_per_line(30)
    f.set_row_spacing(4)
    f.set_column_spacing(4)
    f.set_homogeneous(False)
    return f


def margins(w, n=6, sides=("top", "bottom", "start", "end")):
    for s in sides:
        getattr(w, f"set_margin_{s}")(n)
    return w


def label(text="", css=(), **kw):
    lb = Gtk.Label(label=text, xalign=0, **kw)
    for c in css:
        lb.add_css_class(c)
    return lb
