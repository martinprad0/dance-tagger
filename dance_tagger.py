#!/usr/bin/env python3
"""Dance Tagger: classify event videos by section of the event (time) and by person.

    ./dance_tagger.py [FOLDER ...]   default: the folders used last time, else the newest dated
                                     folder in ~/Videos/ZV-E10

Tabs: Folders (which folders, refresh) · Tagging · People (directory: Instagram, phone, other
names, your own fields) · Tag settings (categories and tags for the sections).

Every video gets a text file with the same name in its folder's tags/, rewritten on every change:

    FOLDER/tags/C20261004_1250.json
    {"time": "top 8 popping", "people": ["lucy", "juan"], "additional": ["misc"],
     "time_tags": {"Round": "top 8", "Style": "popping"}, ...}

Code: tagger/app.py (window, tabs), model.py (data + files), timeline.py, sections.py, people.py,
player.py, clips.py, folders.py, directory.py + people_db.py, tag_settings.py, config.py
(settings in ~/.config/dance_tagger/settings.json), widgets.py.

Shortcuts (Tagging tab)
    Enter            save the people, next clip       Shift+Enter / +   one more person
    Tab              complete the first suggestion    Ctrl+R            same people as 2 clips ago
    Ctrl+N           next clip without tags           Page Up/Down      previous / next clip
    Ctrl+D Ctrl+M Ctrl+U Ctrl+G    discarded, misc, unwanted, group
    Ctrl+I / Ctrl+O  the selected section starts / ends at the open clip
    Ctrl+S           replay the clip (frames or full video, "…" menu on the video)
    Ctrl+Space       play / pause                     Alt+Left/Right    -/+5 s
    Ctrl+wheel       zoom the timeline around the open clip
    Double-click or Ctrl+click a section (timeline band or list): open its first clip
    Drag the left / right border of a section's band: move its start / end

Docs: README.md (features, file formats, code layout), CLAUDE.md (rules for changing the code).
Test: tools/smoke_test.py (works on a temporary copy; the real tags are never touched).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tagger.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
