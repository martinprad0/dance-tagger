#!/usr/bin/env python3
"""Send an event's tagging data from the editing computer to the server and rebuild its folders there.

    tools/sync_server.py MyJam2026 [--no-export]

Run it on the editing computer after changing tags, people or sections (a wrong name, a moved section …).
Paths and tag labels ("labels": {"Round": {"prelims": "Filtros"}}, used in the link names) come
from events.json. Steps:
  1. export_event.py on the editing computer into local_out (skipped with --no-export, or when local_out is
     gone): exports any video that is newly not discarded and rebuilds the editing computer's own links
  2. the tools (export_event.py, update_event.py, events.json) -> the server ~/opt/dance_tagger/tools/
  3. the data -> the server, outside the NAS share and the public site:
       ~/Videos/ZV-E10/people.json (mode 600), ~/Videos/ZV-E10/<folder>/tags/ and
       import_metadata/, ~/.config/dance_tagger/settings.json
  4. new videos in local_out/Files -> server_out/Files (existing files are never rewritten),
     then the edited videos' links (local_out/Edited/, as they are) and their tag files
     (Metadata/tags/*_edit.json)
  5. on the server: update_event.py EVENT, which rebuilds People/, Moments/, Metadata/ and checks
     the links

the editing computer's files are only read. On the server only the copies above, the links and Metadata/ change.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path.home() / "Videos" / "ZV-E10"
SETTINGS = Path.home() / ".config" / "dance_tagger" / "settings.json"
HOST = os.environ.get("DANCE_TAGGER_HOST", "")   # ssh host of the server


def run(cmd):
    print("$ " + " ".join(cmd), flush=True)
    if subprocess.run(cmd).returncode:
        sys.exit(f"failed: {cmd[0]}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("event")
    p.add_argument("--no-export", action="store_true", help="skip step 1 (the export on the editing computer)")
    a = p.parse_args()
    if not HOST:
        sys.exit("set DANCE_TAGGER_HOST to the server's ssh host")

    ev = json.loads((HERE / "events.json").read_text()).get(a.event) or sys.exit(f"unknown event {a.event}")
    folders = [DATA / f for f in ev["folders"]]
    local = Path(ev["local_out"]).expanduser()
    remote = ev["server_out"]

    if not a.no_export and local.is_dir():
        run([sys.executable, str(HERE / "export_event.py"), *map(str, folders), "--out", str(local),
             "--labels", json.dumps(ev.get("labels", {}))])
    run(["ssh", HOST, "mkdir -p ~/opt/dance_tagger/tools ~/.config/dance_tagger && "
         "mkdir -p -m 700 ~/Videos/ZV-E10 && chmod 700 ~/Videos/ZV-E10"])
    run(["rsync", "-a", *(str(HERE / f) for f in ("export_event.py", "update_event.py", "events.json")),
         f"{HOST}:opt/dance_tagger/tools/"])
    run(["rsync", "-a", "--chmod=F600", str(DATA / "people.json"), f"{HOST}:Videos/ZV-E10/"])
    if SETTINGS.exists():
        run(["rsync", "-a", str(SETTINGS), f"{HOST}:.config/dance_tagger/"])
    for f in folders:
        subs = [str(f / s) for s in ("tags", "import_metadata") if (f / s).is_dir()]
        run(["rsync", "-a", "--delete", *subs, f"{HOST}:Videos/ZV-E10/{f.name}/"])
    if (local / "Files").is_dir():
        run(["rsync", "-a", "--ignore-existing", "--info=name1", f"{local}/Files/", f"{HOST}:{remote}/Files/"])
        edit_tags = sorted(map(str, (local / "Metadata" / "tags").glob("*_edit.json")))
        if (local / "Edited").is_dir() or edit_tags:
            run(["ssh", HOST, f"mkdir -p '{remote}/Edited' '{remote}/Metadata/tags'"])
        if (local / "Edited").is_dir():
            run(["rsync", "-a", "--info=name1", f"{local}/Edited/", f"{HOST}:{remote}/Edited/"])
        if edit_tags:
            run(["rsync", "-a", *edit_tags, f"{HOST}:{remote}/Metadata/tags/"])
    else:
        print(f"note: {local}/Files is not here, so new videos can't be sent; links are still rebuilt")
    run(["ssh", HOST, f"python3 ~/opt/dance_tagger/tools/update_event.py {a.event}"])


if __name__ == "__main__":
    main()
