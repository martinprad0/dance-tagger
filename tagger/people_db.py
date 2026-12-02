"""The people directory: extra information about each person (Instagram, phone, other names, ...).

One file for every event, ~/Videos/ZV-E10/people.json:
    {"fields": [{"key", "label", "type", "options"}], "people": {"Lucy": {"instagram": "@lucy", ...}}}

Field types: text, number, yes/no, one of a list (choice), list of things.
"""

import json
import re

from .config import PEOPLE_FILE
from .model import clean, write_atomic

TYPES = {"text": "Text", "number": "Number", "yesno": "Yes / no", "choice": "One of a list",
         "list": "List of things"}
DEFAULT_FIELDS = [{"key": "instagram", "label": "Instagram", "type": "text", "options": []},
                  {"key": "phone", "label": "Phone", "type": "text", "options": []},
                  {"key": "other_names", "label": "Other names", "type": "list", "options": []}]
ALIASES = "other_names"


class PeopleDB:
    def __init__(self, path=PEOPLE_FILE):
        self.path = path
        self.fields, self.people = [dict(f) for f in DEFAULT_FIELDS], {}
        try:
            d = json.loads(path.read_text())
            self.fields = d.get("fields") or self.fields
            self.people = d.get("people") or {}
        except (OSError, ValueError):
            pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self.path, json.dumps({"fields": self.fields, "people": self.people},
                                           ensure_ascii=False, indent=2) + "\n")

    # -- people --
    def info(self, name):
        return self.people.get(name, {})

    def set_value(self, name, key, value):
        p = self.people.setdefault(name, {})
        if value in (None, "", []):
            p.pop(key, None)
        else:
            p[key] = value
        if not p:
            self.people.pop(name, None)
        self.save()

    def rename(self, old, new):
        if old in self.people:
            mine = self.people.pop(old)
            self.people[new] = {**self.people.get(new, {}), **mine}
            self.save()

    def delete(self, name):
        if self.people.pop(name, None) is not None:
            self.save()

    def aliases(self):
        """{other name, lower case: name} from the "Other names" field."""
        out = {}
        for name, info in self.people.items():
            for a in info.get(ALIASES) or []:
                out[clean(a).lower()] = name
        return out

    # -- fields --
    def add_field(self, label, kind="text"):
        key = base = re.sub(r"\W+", "_", label.lower()).strip("_") or "field"
        n = 2
        while any(f["key"] == key for f in self.fields):
            key, n = f"{base}_{n}", n + 1
        self.fields.append({"key": key, "label": label, "type": kind, "options": []})
        self.save()

    def update_field(self, key, **changes):
        f = next(f for f in self.fields if f["key"] == key)
        f.update(changes)
        self.save()

    def remove_field(self, key):
        self.fields = [f for f in self.fields if f["key"] != key]
        for info in self.people.values():
            info.pop(key, None)
        self.people = {n: i for n, i in self.people.items() if i}
        self.save()

    def move_field(self, key, d):
        i = next(k for k, f in enumerate(self.fields) if f["key"] == key)
        j = max(0, min(len(self.fields) - 1, i + d))
        self.fields.insert(j, self.fields.pop(i))
        self.save()
