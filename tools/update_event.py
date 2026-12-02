#!/usr/bin/env python3
"""Rebuild an event's People/, Moments/ and Metadata/ on the server from the tags sent by the editing computer.

    tools/update_event.py MyJam2026 [-n]

Runs on the server (tools/sync_server.py on the editing computer sends the data and then calls it); it can also be
run there by hand. The event's folders and paths come from events.json next to this script:

    ~/Videos/ZV-E10/<folder>/tags/             tag files (copied from the editing computer)
    ~/Videos/ZV-E10/people.json                people directory (copied, mode 600, not served)
    <server_out>/Files/                        the videos, already there

It calls export_event.py --links-only, so only symlinks and Metadata/ change, never a video.
Then it prints the links that were added or removed (People/, Moments/, and Edited/, which
the editing computer sends as it is) and checks that none is broken.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path.home() / "Videos" / "ZV-E10"


def links(out):
    found = {}
    for top in ("People", "Moments", "Edited"):
        if (out / top).is_dir():
            for p in (out / top).rglob("*"):
                if p.is_symlink():
                    found[str(p.relative_to(out))] = p
    return found


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("event")
    p.add_argument("-n", "--dry-run", action="store_true", help="only show the numbers")
    a = p.parse_args()

    events = json.loads((HERE / "events.json").read_text())
    if a.event not in events:
        sys.exit(f"unknown event {a.event}; events.json has: {', '.join(events)}")
    ev = events[a.event]
    out = Path(ev["server_out"]).expanduser()
    folders = [DATA / f for f in ev["folders"]]
    for f in folders:
        if not (f / "tags").is_dir():
            sys.exit(f"missing {f / 'tags'}: run tools/sync_server.py on the editing computer first")

    before = {k: str(v.readlink()) for k, v in links(out).items()}
    cmd = [sys.executable, str(HERE / "export_event.py"), *map(str, folders), "--out", str(out),
           "--links-only", "--labels", json.dumps(ev.get("labels", {}))] + (["-n"] if a.dry_run else [])
    if subprocess.run(cmd).returncode:
        sys.exit("export_event.py failed")
    if a.dry_run:
        return
    now = links(out)
    after = {k: str(v.readlink()) for k, v in now.items()}
    gone = sorted(k for k in before if before[k] != after.get(k))
    new = sorted(k for k in after if after[k] != before.get(k))
    for k in gone:
        print(f"  - {k}")
    for k in new:
        print(f"  + {k}  ->  {Path(after[k]).name}")
    broken = [k for k, v in now.items() if not v.exists()]
    for k in broken:
        print(f"  BROKEN {k}")
    print(f"{len(now)} links, {len(new)} new or changed, {len(gone)} removed or changed, "
          f"{len(broken)} broken")
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()
