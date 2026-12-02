# Dance Tagger

**Sort a whole dance event's footage in an evening.** Dance Tagger is a GTK 4 desktop app for the hundreds of short clips a battle or jam produces: mark which part of the event each clip belongs to (*top 8 popping*, *finals openstyle*…) on a timeline, type who is dancing with autocomplete, and flag the rest. The tags then drive everything after it: per-dancer folders, per-round folders, and the captions of the uploads.

![Tagging a demo event: sections on the timeline, the clip list with who is in each battle, the player, and the people boxes](docs/tagging.png)

- **Time:** which part of the event a clip belongs to. Sections are drawn as bands on a timeline built from each clip's recording time, and are dragged to resize.
- **People:** who is in it, typed with autocomplete from a people directory (Instagram, other names, custom fields). *Ctrl+R* repeats the people from two clips ago, because battles go in turns.
- **Flags:** *discarded*, *misc*, *unwanted* or *group*.

Everything is saved as one small JSON file per video, next to the videos, so later scripts can read it. `tools/export_event.py` turns a tagged event into `People/<name>/` and `Moments/<style>/<round>/` folders of links, ready to share.

```
./dance_tagger.py [FOLDER ...]
```

With no folder given, it opens the folders used last time; on first use, the newest dated folder in `~/Videos/ZV-E10` (change it with `DANCE_TAGGER_VIDEOS`). The app picks up new videos by itself while a camera import is still writing.

### Try it with the demo event

```
tools/make_demo.py /tmp/demo-event                     # 14 generated clips, made-up dancers
DANCE_TAGGER_VIDEOS=/tmp/demo-event ./dance_tagger.py
```

### Tests

```
python3 -m pyflakes tagger dance_tagger.py tools
tools/smoke_test.py /tmp/demo-event/26031401           # opens the real window on a throwaway copy, prints PASS/FAIL per check
```

## Requirements

- Python 3.11 or newer, with PyGObject, GTK 4.12 or newer and GStreamer. Nothing to install beyond the system packages; it runs on Fedora as is. Linux only so far.
- Playback goes through GStreamer, so HEVC needs an HEVC decoder plugin (for example `nvh265dec` from gst-plugins-bad on NVIDIA, or `vah265dec` on Intel/AMD).
- `pyflakes` is optional, for linting.

## The four tabs

### 1. Folders
- Tick the folders to work on. Several folders show together as one timeline, for example an event over two days.
- The list shows the folders in `~/Videos/ZV-E10` that contain videos, plus any added with **Add folder…**.
- Each folder shows how many videos it holds, how many are tagged, and "importing now" while `import-sd` is writing into it.
- **Refresh videos** looks for new videos. The app also does this every 20 s.

### 2. Tagging
- **Timeline (top):** the whole event, from the first video to the last, at their real recording times.
  - Coloured bands are the sections, and pauses between videos (4 min or more) are shaded with their length.
  - The bar under each video shows its state:
    - green: has people
    - yellow: misc
    - gray: discarded
    - red: unwanted (this wins over the others)
  - Click a video to open it. Shift+click selects a range.
  - Click a section's band to select it, and click it again to unselect it. Double-click or Ctrl+click opens the section's first video.
  - **Drag the left or right border of a band** to move the section's start or end, like trimming a track in a video editor. The border snaps to the videos. Growing into the next section takes those videos from it; shrinking leaves videos without a section.
  - Ctrl+wheel and the zoom buttons zoom around the open video. The wheel alone scrolls. ⤢ shows everything.
- **Left, Clips tab:** every video, with its section, people and flags.
  - The search box finds videos by person (also by their other names), by section name or tag, or by file name.
  - The menu filters to videos without tags, the selected range, or discarded videos.
- **Left, Sections tab:**
  - **New section:** select videos on the timeline first. The new section starts without tags and selected; then pick one tag per category to name it.
  - The selected section expands to show **Start here (Ctrl+I)** and **End here (Ctrl+O)**.
- **Middle, player:** the **…** button at the top left of the video sets how a video plays when it opens:
  - **Show frames:** silent short jumps through the whole video, a quick look at who is in it.
  - **Play the full video:** from the beginning, the middle or a random moment.
- **Right, people of the open video:**
  - One box per person, and **+** adds a box. Suggestions come from names already used: names in nearby videos first, then the most used. The People tab's other names also match.
  - **Filter autocomplete:** suggests only people already tagged in videos of the same section. The menu next to it switches to the same tag of one category instead, e.g. "same Style" suggests everyone who danced popping in any round.
  - **Same as 2 clips ago** (Ctrl+R) copies the people of the video two back, because battles alternate turns. **Reset** clears the video's people and flags.
  - The flags are ❌ Discarded, ⭐ Misc, 🤮 Unwanted and 👥 Group.

### 3. People
- A directory of everyone tagged or added, with extra information: Instagram, phone and other names to start with.
- **Filter by section tags** offers every section tag that has at least one tagged person, with the number of people.
  - Click a tag once to require it (✓), again to exclude it (✕), a third time to turn it off.
  - Required tags in one category are alternatives (popping *or* hiphop). Required tags in different categories must meet in the same video (top 8 *and* popping).
  - An excluded tag hides everyone who appears in a video with that tag.
- **Fields** lets you add, rename, reorder or remove fields. Field types are text, number, yes/no, one of a list, and list of things.
- *Other names* also work while tagging: typing one saves the person's main name.
- Rename here also renames the person in every video of the open folders.
- Under the fields, **Videos** lists the videos the person is tagged in (open folders only), with the section, who else is in it, and the flags.
  - Clicking one makes it the open clip in the Tagging tab. It loads without playing and starts playing when you go back to Tagging.

### 4. Tag settings
- The section tags are organised as categories, each with its own tags. A section's name is its tags in this order, e.g. Round *top 8* + Style *popping* = "top 8 popping".
- Add, rename or delete categories, and tick "several per section" for categories where a section can have more than one tag.
- Drag ⠿ to reorder categories. Drag tags to reorder them or move them to another category.
- Click a tag to rename it, move it left or right (◀ ▶), or delete it. Every change updates the sections that use the tag.

## Keyboard (Tagging tab)

| Keys | Action |
|---|---|
| Enter | save the people, next video |
| Shift+Enter, or **+** | one more person box |
| Tab | complete the first suggestion |
| Backspace in an empty box | remove that box |
| Ctrl+R | same people as 2 videos ago (battles go in turns) |
| Ctrl+N | next video without tags |
| Page Up / Page Down | previous / next video |
| Ctrl+D / Ctrl+M / Ctrl+U / Ctrl+G | discarded / misc / unwanted / group |
| Ctrl+I / Ctrl+O | selected section starts / ends at the open video |
| Ctrl+S | replay the open video (frames or full) |
| Ctrl+Space | play / pause |
| Alt+Left / Alt+Right | −5 s / +5 s |
| Ctrl+wheel | zoom the timeline around the open video |

## Files it writes

All writes are atomic: a hidden `.NAME.part` file is written and then renamed over the target.

**Per video:** `FOLDER/tags/<video name without extension>.json`. The file is rewritten on every change, and deleted when the video has no tags at all.

```json
{
  "time": "top 8 popping",
  "people": ["lucy", "juan"],
  "additional": ["misc"],
  "time_tags": {"Round": "top 8", "Style": "popping"},
  "video": "C20261004_1340.MP4",
  "recorded": "2026-10-04T19:52:24-0500",
  "duration_s": 66.07
}
```

- `time` is the section name, or `null` when the video is in no section or the section has no tags.
- `time_tags` lists each category's tag. It is a string, or a list for categories marked "several per section".
- `additional` holds any of `discarded`, `misc`, `unwanted`, `group`.

**Sections:** `FOLDER/tags/_sections.json` holds the sections that **start** in this folder:

```json
{"sections": [{"name": "top 8 popping", "tags": {"Round": ["top 8"], "Style": ["popping"]},
               "start": "C20261004_1333", "end": "C20261004_1368", "color": 7}]}
```

- `start` and `end` are the first and last video (file name without extension). Videos added later between them belong to the section automatically.
- A section that reaches into a folder that isn't open is kept as it is and saved back unchanged (`Day.hidden`).
- Sections from before categories existed (only a `name`) get their `tags` from the name when loaded.

**People directory:** `~/Videos/ZV-E10/people.json`, shared by all events:

```json
{"fields": [{"key": "instagram", "label": "Instagram", "type": "text", "options": []}, ...],
 "people": {"Lucy": {"instagram": "@lucy", "other_names": ["luz"]}}}
```

**Settings:** `~/.config/dance_tagger/settings.json` holds:
- the tag categories and their tags
- the folders being worked on and any added folders
- the playback mode
- the autocomplete filter (on/off, and by section or by category)

An old `stages`/`styles` settings file is migrated to two categories, *Round* and *Style*.

## Code layout

```
dance_tagger.py        launcher (adds this folder to sys.path, calls tagger.app.main)
tagger/
  app.py               App (Gtk.Application): the window, the four tabs, keyboard shortcuts, and the
                       shared state: day, cur (open video), sel (timeline range), anchor, section (picked)
  model.py             Day: videos of the chosen folders, tags, sections, all file reading/writing;
                       mp4_times() reads start time + duration from the MP4 mvhd box (no ffprobe)
  config.py            constants (paths, FLAGS, PALETTE) and Settings (dict + save, categories,
                       compose()/parse() of section names)
  timeline.py          Timeline (ScrolledWindow + DrawingArea, cairo): drawing, clicks, border drag, zoom
  sections.py          Sections panel (Tagging tab, left): category chips, section list, Start/End here
  clips.py             Clips panel (Tagging tab, left): list of videos with filters
  player.py            Player: Gtk.Video + GtkMediaFile, "…" menu, frames sweep, start point
  people.py            People panel (Tagging tab, right): person boxes, suggestions, flags
  folders.py           Folders tab
  directory.py         People tab (UI); people_db.py: PeopleDB, the people.json store and its fields
  tag_settings.py      Tag settings tab: categories/tags, drag and drop
  widgets.py           CSS and small widget helpers (button, label, flowbox, margins)
tools/
  smoke_test.py        end-to-end test on a throwaway copy of a real folder
  export_event.py      the event export (see below); --links-only on the server
  sync_server.py       editing computer -> server: data, new videos, then update_event.py there
  update_event.py      on the server: rebuild People/Moments/Metadata from the synced tags
  events.example.json  each event's folders and output paths (copy to events.json)
  make_demo.py         a demo event with generated clips
```

How the pieces connect:

- Panels never talk to each other. They call `App` methods, which update the model and then refresh the panels:
  - `select(i, extend)`: open a video or extend the range
  - `changed()`: the open video's tags changed
  - `pick_section(s)`, `open_section(s)`, `new_section()`, `delete_section()`
  - `section_edge(edge, i, s)`: also used by the border drag
  - `sections_changed()`, `tags_changed()`, `people_changed()`
- `Day` is the only code that writes the tag files. `PeopleDB` writes `people.json`, and `Settings` writes `settings.json`.
- The people boxes are saved by `People.commit()` when a box loses focus, on Enter, and before another video opens (`App.select` calls it first).
- **Positions shift.** A video arriving from an import is sorted into the list and moves every later position by one. So:
  - the people panel is tied to the stem of the video it shows (`People.shown`), not to `App.cur`
  - `App.changed(stem)` takes a stem
  - `App.rescan()` converts `cur`/`sel`/`anchor` to stems **before** `Day.scan()` and back afterwards
  - Never keep a list position across a rescan. (Getting this wrong once caused one video's names to overwrite the previous video's.)
- **Closing the app** (`App.do_shutdown`) saves the boxes, then stops and clears the player before the window goes. A video pipeline still decoding at exit crashes (SIGSEGV) in GStreamer's GL thread.
- **Zoom** (`Timeline.zoom`) anchors on the open video. While GTK is still laying out the new width, the real scroll value is clamped to the old width, so the target is kept in `Timeline.pending` and every zoom step starts from it (`scroll_x()`).
- Videos are sorted by recording time (`mvhd` creation time, UTC, shown in local time). Clips are identified by file stem, which is unique for this camera's names.

## Testing

```
tools/smoke_test.py [FOLDER]
```

- Symlinks the folder's videos into a temporary folder and copies its `tags/`, a temporary settings folder and a temporary people directory. **The real files are never written.**
- Opens the real window for about 10 s, drives it through the `App`/panel methods and prints PASS/FAIL for each check:
  - section tags and their files, double-click on a section, saving when switching video
  - border drag
  - fast zoom steps staying on the open video
  - **a video arriving mid-typing** (one video is held back and added during the test)
  - same as 2 ago, reset, bar colours
  - both filters
  - the person's video list (clicking one, no playback off the Tagging tab), the clip search
  - tag settings, other names, playback
- A clean exit (status 0) is part of the test: a crash at exit shows up as status 139.
- Exits with status 1 if any check fails.

To lint: `python3 -m pyflakes tagger dance_tagger.py tools`.

## Exporting an event

```
tools/export_event.py FOLDER [FOLDER ...] --out ~/Videos/MyJam2026 [-n] [--audio aac|copy]
```

Builds a shareable event folder from the tags. **Discarded videos are left out.**

```
OUT/Files/<video>                                   the videos
OUT/People/<person>/<k> - <section>_<n>.MP4         relative symlinks into Files/, no copies
OUT/People/<person>/<k> - <section>_misc[_<n>].MP4  misc clips; numbered only when there are several
OUT/Moments/<Style>/<Round>/<names>[_<n>].MP4       "Other" when a tag is missing; numbered when
                                                    the same names come back in that moment
OUT/Metadata/tags/, OUT/Metadata/import_metadata/   tag files and camera metadata
```

- Numbers count in recording order, so they follow the rounds: `top 8 popping_1`, `_2`, `_3`.
- In `People/`, each file also starts with `<k> - `: its place among that person's clips in recording order (`01 - prelims popping_1.MP4`, `02 - …`). Sorting the folder by name then sorts it by date.
- Unwanted clips keep their place in the numbering, and their link names start with `[MAL GRABADO LO SIENTO] `.
- Clips with nobody tagged are `Unknown` in Moments. Several people in one clip are joined with ` & `.

- `--audio aac` (the default) copies the video stream bit for bit and makes the audio AAC 320k. A hash check proves the video is unchanged.
  - Instagram and phone galleries take HEVC + AAC in MP4. FLAC in MP4, which `import-sd` produces, they don't.
  - `--audio copy` keeps the files exactly as they are.
- The originals are only read. Running it again skips finished videos and rebuilds `People/` and `Moments/` from the current tags.
- Names are made safe for Windows/SMB clients: `\ / : * ? " < > |` become `_`.
- Copy the result elsewhere with `rsync -a`, which keeps the symlinks.

- **Edited videos** (made by hand, e.g. in Resolve) live next to the clips: `OUT/Files/<stem>_edit.MP4`, a tag file `OUT/Metadata/tags/<stem>_edit.json` (a copy of the source clip's, with `"edited"` in `additional` and `"edited_from"`), and links in `OUT/Edited/<section>/`. The export never builds or removes them: `--links-only` skips `*_edit` files and the `Metadata/tags` cleanup keeps their tag files. `sync_server.py` sends them (Files, `Edited/` as it is, the `*_edit.json` tag files) and `update_event.py` checks the `Edited/` links too.
- `--links-only` (used on the server): the videos are the ones already in `OUT/Files`, and their tags come from `FOLDER/tags`. Nothing is encoded; only `People/`, `Moments/` and `Metadata/` are rebuilt. A clip discarded since then loses its links, but its file stays.
- Each run also removes tag files of videos that are no longer exported from `Metadata/tags`.
- `--labels '{"Round": {"prelims": "Filtros"}}'` renames tags in the link names only (`Moments/Popping/Filtros/…`, `People/x/01 - Filtros Popping_1.MP4`); the tag files keep the tags. `sync_server.py` and `update_event.py` pass the event's `labels` from `events.json`, which the uploader's *Tags & text* page edits.

### Keeping the server up to date
```
DANCE_TAGGER_HOST=myserver tools/sync_server.py MyJam2026   # on the editing computer, after changing tags, names, sections or people
```
`tools/events.json` (start from `tools/events.example.json`) holds each event's folders and its output paths on the editing computer and the server. The script:
1. Runs the export on the editing computer, which picks up any clip that is no longer discarded.
2. Copies the tools (`export_event.py`, `update_event.py`, `events.json`) to the server `~/opt/dance_tagger/tools/`.
3. Copies the data to the server, outside the NAS share and the public site:
   - `~/Videos/ZV-E10/people.json` (mode 600, folder 700)
   - `~/Videos/ZV-E10/<folder>/tags/` and `import_metadata/`
   - `~/.config/dance_tagger/settings.json`
4. Sends new videos to the server's `Files/`; existing files are never rewritten.
5. Runs **`update_event.py MyJam2026` on the server**. It rebuilds `People/`, `Moments/` and `Metadata/` with `--links-only`, prints every link added or removed, and fails if a link is broken.

On the server the last step can also be run by hand:
```
python3 ~/opt/dance_tagger/tools/update_event.py MyJam2026 [-n]
```
The server never reaches into the editing computer: the editing computer sends the data and the server rebuilds from it.

## Known limits

- Portrait videos play unrotated in the player. GtkVideo ignores the rotation flag; the files themselves are fine.
- Rename in the People tab only renames inside the folders that are open.
- Two videos with the same file name in different open folders would share one tag entry. The ZV-E10 names include the date, so this doesn't happen with its videos.
## License

MIT
