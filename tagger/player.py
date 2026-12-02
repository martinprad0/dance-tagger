"""The video player. The "…" menu (top left of the picture) chooses how a clip plays when it opens:

    Show frames   silent short jumps through the whole clip (a quick look at who is in it)
    Full video    plays it with sound, from the beginning, the middle or a random moment
"""

import random
import time

from gi.repository import GLib, Gtk

from .widgets import button, label, margins


class Player(Gtk.Box):
    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.app = app
        self.settings = app.settings
        self.media = None
        self.duration = 0
        self.pending_seek = None
        self.sweep_on = False
        self.points, self.point_i, self.next_jump = [], 0, 0
        self.waiting = False        # loaded while another tab is shown: plays when Tagging is back
        self.set_size_request(640, -1)

        overlay = Gtk.Overlay(vexpand=True, hexpand=True)
        self.video = Gtk.Video(autoplay=False, vexpand=True, hexpand=True)
        overlay.set_child(self.video)
        menu = Gtk.MenuButton(label="…", halign=Gtk.Align.START, valign=Gtk.Align.START,
                              tooltip_text="Playback options")
        menu.add_css_class("menu-btn")
        margins(menu, 8)
        menu.set_popover(self.build_menu())
        overlay.add_overlay(menu)
        self.append(overlay)

        row = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        for text, tip, cb in (("◀ Prev", "Page Up", lambda: app.step(-1)),
                              ("−5 s", "Alt+Left", lambda: self.seek_rel(-5)),
                              ("⏯", "Ctrl+Space", self.play_pause),
                              ("+5 s", "Alt+Right", lambda: self.seek_rel(5)),
                              ("Next ▶", "Page Down", lambda: app.step(1))):
            row.append(button(text, cb, tip))
        self.replay_btn = button("Replay", self.replay, "Ctrl+S: play the clip again the chosen way")
        row.append(self.replay_btn)
        self.append(row)
        GLib.timeout_add(100, self.tick)

    def build_menu(self):
        s = self.settings
        box = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), 10)
        box.append(label("When a clip opens", ("title",)))
        frames = Gtk.CheckButton(label="Show frames (silent jumps through the clip)")
        full = Gtk.CheckButton(label="Play the full video", group=frames)
        (frames if s["mode"] == "frames" else full).set_active(True)
        box.append(frames)

        frames_opts = Gtk.Box(spacing=6)
        margins(frames_opts, 24, ("start",))
        jumps = Gtk.SpinButton.new_with_range(3, 30, 1)
        jumps.set_value(s["jumps"])
        jumps.connect("value-changed", lambda w: s.set("jumps", int(w.get_value())))
        every = Gtk.SpinButton.new_with_range(0.5, 5, 0.25)
        every.set_digits(2)
        every.set_value(s["jump_s"])
        every.connect("value-changed", lambda w: s.set("jump_s", w.get_value()))
        for w in (jumps, Gtk.Label(label="jumps, every"), every, Gtk.Label(label="s")):
            frames_opts.append(w)
        frames_rev = Gtk.Revealer(child=frames_opts, reveal_child=s["mode"] == "frames")
        box.append(frames_rev)

        box.append(full)
        full_opts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        margins(full_opts, 24, ("start",))
        full_opts.append(label("Start at:"))
        first = None
        for key, text in (("beginning", "the beginning"), ("middle", "the middle"),
                          ("random", "a random moment")):
            r = Gtk.CheckButton(label=text, group=first)
            first = first or r
            r.set_active(s["start"] == key)
            r.connect("toggled", lambda w, k=key: w.get_active() and s.set("start", k))
            full_opts.append(r)
        mute = Gtk.CheckButton(label="mute", active=s["muted"])
        mute.connect("toggled", lambda w: (s.set("muted", w.get_active()), self.apply_mute()))
        full_opts.append(mute)
        full_rev = Gtk.Revealer(child=full_opts, reveal_child=s["mode"] == "full")
        box.append(full_rev)

        def mode(w, m):
            if w.get_active():
                s.set("mode", m)
                frames_rev.set_reveal_child(m == "frames")
                full_rev.set_reveal_child(m == "full")
        frames.connect("toggled", mode, "frames")
        full.connect("toggled", mode, "full")
        pop = Gtk.Popover(child=box)
        pop.connect("closed", lambda *_: self.app.focus_people())
        return pop

    # -- loading --
    def load(self, clip, play=True):
        """Open a clip; with play=False (another tab is shown) it waits for resume()."""
        self.stop()
        self.duration = clip.duration
        self.media = Gtk.MediaFile.new_for_filename(str(clip.path))
        self.media.set_loop(True)
        self.video.set_media_stream(self.media)
        self.waiting = not play
        if play:
            self.replay()

    def resume(self):
        """Back on the Tagging tab: play a clip that was opened from another tab."""
        if self.waiting:
            self.waiting = False
            self.replay()

    def stop(self):
        self.sweep_on = False
        self.pending_seek = None
        if self.media:
            self.media.pause()
            self.video.set_media_stream(None)
            self.media.clear()          # closes the GStreamer pipeline now, not at some later GC
            self.media = None
        self.update_btn()

    def replay(self):
        """Play the open clip the way the menu says: frames, or the full video from its start point."""
        if not self.media:
            return
        self.apply_mute()
        if self.settings["mode"] == "frames":
            n, d = self.settings["jumps"], self.duration
            self.points = [d * (0.03 + k * 0.92 / (n - 1)) for k in range(n)]
            self.point_i, self.next_jump, self.sweep_on = 0, 0, True
        else:
            self.sweep_on = False
            start = self.settings["start"]
            self.pending_seek = (0 if start == "beginning" else self.duration / 2 if start == "middle"
                                 else random.uniform(0, self.duration * 0.85))
        self.media.play()
        self.update_btn()

    def apply_mute(self):
        if self.media:
            self.media.set_muted(self.settings["mode"] == "frames" or self.settings["muted"])

    # -- controls --
    def play_pause(self):
        if self.media:
            self.sweep_on = False
            self.media.pause() if self.media.get_playing() else self.media.play()
            self.update_btn()

    def pause(self):
        if self.media:
            self.sweep_on = False
            self.media.pause()
            self.update_btn()

    def seek_rel(self, s):
        if self.media and self.media.is_seekable():
            self.sweep_on = False
            d = self.media.get_duration() or int(self.duration * 1e6)
            self.media.seek(int(max(0, min(d - 1e5, self.media.get_timestamp() + s * 1e6))))
            self.update_btn()

    def tick(self):
        m = self.media
        if not (m and m.is_prepared()):
            return True
        if self.pending_seek is not None:
            if self.pending_seek > 0.5:
                m.seek(int(self.pending_seek * 1e6))
            self.pending_seek = None
        if not self.sweep_on:
            return True
        now = time.monotonic()
        if now < self.next_jump:
            return True
        if self.point_i >= len(self.points):
            self.sweep_on = False
            m.pause()
        else:
            m.seek(int(self.points[self.point_i] * 1e6))
            m.play()
            self.point_i += 1
            self.next_jump = now + self.settings["jump_s"]
        self.update_btn()
        return True

    def update_btn(self):
        self.replay_btn.set_label(f"Frames {self.point_i}/{len(self.points)}" if self.sweep_on else "Replay")
