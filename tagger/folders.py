"""Folders tab: which folders are being worked on (one or several together), and refreshing them."""

import subprocess
from pathlib import Path

from gi.repository import Gio, Gtk

from .config import SECTIONS_FILE, TAG_DIR, VIDEOS
from .model import video_files
from .widgets import button, label, margins


def candidate_folders(extra):
    """Folders in ~/Videos/ZV-E10 that hold videos (newest dated ones first), then the added ones."""
    found = []
    if VIDEOS.is_dir():
        subdirs = [d for d in VIDEOS.iterdir() if d.is_dir() and not d.name.startswith((".", "_"))]
        dated = sorted((d for d in subdirs if d.name.isdigit()), key=lambda d: d.name, reverse=True)
        other = sorted((d for d in subdirs if not d.name.isdigit()), key=lambda d: d.name.lower())
        found = [d for d in dated + other if video_files(d)]
    return found + [Path(p) for p in extra if Path(p) not in found]


class Folders(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.app = app
        self.settings = app.settings
        margins(self, 16)
        self.set_size_request(700, -1)
        self.set_halign(Gtk.Align.CENTER)
        self.append(label("Folders", ("title",)))
        self.append(label("Tick the folders to work on. Several folders are shown together, as one "
                          "timeline (e.g. an event over two days). Each video's tags are saved in its "
                          "own folder, in tags/.", ("dim",), wrap=True))
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.append(Gtk.ScrolledWindow(vexpand=True, child=self.list))
        row = Gtk.Box(spacing=8)
        row.append(button("Refresh videos", self.refresh, "Look for new videos in the ticked folders "
                                                           "(also done every 20 s)"))
        row.append(button("Add folder…", self.add_folder, "A folder outside ~/Videos/ZV-E10"))
        self.summary = label(css=("dim",), hexpand=True)
        row.append(self.summary)
        self.append(row)
        self.fill()

    def fill(self):
        self.list.remove_all()
        chosen = {Path(p) for p in self.app.folders}
        extra = [Path(p) for p in self.settings["extra_folders"]]
        for folder in candidate_folders(self.settings["extra_folders"]):
            vids = video_files(folder)
            tagdir = folder / TAG_DIR
            tagged = len([f for f in tagdir.glob("*.json") if f.name != SECTIONS_FILE]) if tagdir.is_dir() else 0
            busy = any(f.name.startswith(".") and f.name.endswith((".part.MP4", ".enc.mp4", ".part.mp4"))
                       for f in folder.iterdir()) if folder.is_dir() else False
            h = margins(Gtk.Box(spacing=10), 6)
            check = Gtk.CheckButton(active=folder in chosen)
            check.connect("toggled", lambda w, f=folder: self.toggle(f, w.get_active()))
            h.append(check)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            texts.append(label(folder.name if folder.parent == VIDEOS else str(folder)))
            texts.append(label(f"{len(vids)} videos · {tagged} tagged"
                               + ("  · importing now" if busy else "")
                               + ("" if folder.is_dir() else "  · folder not found"), ("dim",)))
            h.append(texts)
            h.append(button("Open", lambda f=folder: subprocess.Popen(["xdg-open", str(f)]),
                            "Show the folder in the file manager"))
            if folder in extra:
                h.append(button("Remove", lambda f=folder: self.remove_extra(f), "Take it off this list"))
            self.list.append(h)
        self.update_summary()

    def update_summary(self):
        day = self.app.day
        self.summary.set_label(f"working on {len(self.app.folders)} folder(s), {len(day.clips)} videos"
                               if day else "")

    def toggle(self, folder, on):
        folders = [f for f in self.app.folders if Path(f) != folder] + ([folder] if on else [])
        self.app.set_folders(folders)

    def refresh(self):
        self.app.rescan()
        self.fill()

    def add_folder(self):
        dialog = Gtk.FileDialog(title="Add a folder of videos")
        dialog.set_initial_folder(Gio.File.new_for_path(str(VIDEOS if VIDEOS.is_dir() else Path.home())))

        def done(d, result):
            try:
                f = d.select_folder_finish(result)
            except Exception:           # cancelled
                return
            path = f.get_path()
            if path and path not in self.settings["extra_folders"]:
                self.settings.set("extra_folders", self.settings["extra_folders"] + [path])
            if path:
                self.toggle(Path(path), True)
        dialog.select_folder(self.app.win, None, done)

    def remove_extra(self, folder):
        self.settings.set("extra_folders", [p for p in self.settings["extra_folders"] if Path(p) != folder])
        if folder in [Path(f) for f in self.app.folders]:
            self.toggle(folder, False)
        else:
            self.fill()
