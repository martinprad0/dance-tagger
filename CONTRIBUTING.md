# Working on Dance Tagger

## Data rules
- Tag files and `people.json` hold people's manual work. Never write to real ones while testing: use `tools/smoke_test.py` (it works on a temporary copy) or a demo event from `tools/make_demo.py`.
- The JSON keys in the tag files are a contract, because later scripts read them: `time`, `people`, `additional`, `time_tags`, `video`, `recorded`, `duration_s`. Add keys freely; don't rename or remove them without migrating.
- `additional` values are `discarded`, `misc`, `unwanted`, `group`.

## Code conventions
- GTK 4 through PyGObject; no other dependencies. Widgets are built in code (no .ui files) with the helpers in `widgets.py`.
- Panels call `App` methods and never call each other. `Day` (model.py) is the only writer of tag files. Writes are atomic (`write_atomic`).
- Settings go through `Settings.set()`, or a mutation followed by `Settings.save()`.
- Never keep a clip's list position across `Day.scan()`: an import inserts clips and shifts them. Hold stems (`People.shown`, `App.changed(stem)`, `App.rescan`). The smoke test holds one video back and adds it mid-test to catch this.
- Section identity matters. `App.section` holds the dict object itself, so `Day._free`/`set_edge` keep the picked section's object (`keep=`) and copy the others.
- When adding a feature: update the README (tabs, keyboard table, files), the `dance_tagger.py` docstring if it adds a shortcut, and add a check to `tools/smoke_test.py`.

## Checking a change
```
python3 -m pyflakes tagger dance_tagger.py tools
tools/smoke_test.py FOLDER       # opens the window ~10 s; all checks must PASS
```
Headless: run `gtk4-broadwayd :5 &` and prefix the command with `GDK_BACKEND=broadway BROADWAY_DISPLAY=:5`. Under Broadway the two "zoom … stays on the open clip" checks currently fail; the rest pass.
