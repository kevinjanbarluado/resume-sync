#!/usr/bin/env python3
"""Keep a history of what changed on each profile, and who changed it.

    history.py record [--source ID ...] [--by claude|outside] [--note TEXT] [--preview]
    history.py add --source ID --what TEXT [--old TEXT] [--new TEXT] [--added TEXT ...] [--removed TEXT ...]
    history.py show [--source ID ...] [--since YYYY-MM-DD]

"record" compares facts/ with the last good reading of each profile, saves the differences, and keeps the
new reading for next time. "add" is for changes the facts files don't hold. Both only ever add lines to
history.jsonl. Everything is in ~/.config/resume-sync, unless --folder comes before the command.
"""

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

from compare import link_key, parse_date, same_company, show_date, similar, skill_key, words

HOME = "~/.config/resume-sync"
WHO = {"claude": "changed by Claude, approved by you", "outside": "changed outside resume-sync"}
FIELDS = {"name": "Name", "headline": "Headline", "location": "Location", "email": "Email", "phone": "Phone",
          "yearsExperience": "Years of experience", "pageYear": "Year on the page"}
DATES = {"start": "start date", "end": "end date", "date": "issue date", "expires": "expiry date"}
# For each list: its heading, the field that names an entry, and the other fields worth following.
LISTS = {
    "jobs": ("Jobs", "company", {"title": "job title", "location": "location"}, ("start", "end")),
    "education": ("Education", "school", {"degree": "degree"}, ("start", "end")),
    "certifications": ("Certifications", "name", {"issuer": "issuer"}, ("date", "expires")),
}


# Comparing two readings of the same page

def plain(field, value):
    """The part of a value that matters, so that another way of writing it down isn't a change."""
    if field == "phone":
        return re.sub(r"\D", "", str(value))[-9:]
    if field == "email":
        return str(value).strip().lower()
    return words(value) or str(value).strip()


def entry_changes(area, old, new):
    """The fields that differ, using only the ones both readings show."""
    _, name, texts, dates = LISTS[area]
    found = []
    for field, label in {name: name, **texts, **{d: DATES[d] for d in dates}}.items():
        if old.get(field) and new.get(field) and plain(field, old[field]) != plain(field, new[field]):
            show = (lambda v: show_date(parse_date(v))) if field in dates else str
            found.append((label, show(old[field]), show(new[field])))
    return found


def describe(area, entry):
    _, name, _, dates = LISTS[area]
    start, end = (show_date(parse_date(entry[d])) if entry.get(d) else None for d in dates)
    if area == "certifications":
        return ", ".join(filter(None, [entry[name], entry.get("issuer"), start]))
    return ", ".join(filter(None, [entry.get("title"), entry[name], entry.get("degree"), " – ".join(filter(None, [start, end]))]))


def list_changes(area, before, after):
    """Pairs up the entries, closest match first. What's left over was added or removed."""
    heading, name, _, dates = LISTS[area]
    same_name = same_company if area == "jobs" else similar

    def shares(field):
        return lambda a, b: same_name(a[name], b[name]) and a.get(field) and a.get(field) == b.get(field)

    closest_first = [lambda a, b: not entry_changes(area, a, b), shares(dates[0]), shares("title"),
                     lambda a, b: area != "jobs" and same_name(a[name], b[name])]
    removed, added, found = list(before), list(after), []
    for matches in closest_first:
        for old in list(removed):
            new = next((entry for entry in added if matches(old, entry)), None)
            if new is None:
                continue
            removed.remove(old)
            added.remove(new)
            item = ", ".join(filter(None, [old[name], old.get("title")]))
            found += [{"what": f"{item}: {label}", "old": x, "new": y} for label, x, y in entry_changes(area, old, new)]
    if added or removed:
        found.append({"what": heading, "added": [describe(area, e) for e in added],
                      "removed": [describe(area, e) for e in removed]})
    return found


def without_partial(change, before, after, area):
    """A partial list can't show that something is gone, or that something is new since then."""
    if "added" in change:
        if area in before.get("partial", []):
            change["added"] = []
        if area in after.get("partial", []):
            change["removed"] = []
        return bool(change["added"] or change["removed"])
    return True


def changes(before, after):
    found = []
    for field, label in FIELDS.items():
        old, new = before.get(field), after.get(field)
        if old and new and plain(field, old) != plain(field, new):
            found.append({"what": label, "old": str(old), "new": str(new)})
    old_links, new_links = before.get("links") or {}, after.get("links") or {}
    for kind in old_links:
        if new_links.get(kind) and link_key(old_links[kind]) != link_key(new_links[kind]):
            found.append({"what": f"{kind.capitalize()} link", "old": old_links[kind], "new": new_links[kind]})

    for area in (*LISTS, "skills"):
        # A missing list means the page doesn't cover it. An empty one means everything on it was removed.
        if before.get(area) is None or after.get(area) is None:
            continue
        if area == "skills":
            old, new = ({skill_key(s): s for s in facts[area]} for facts in (before, after))
            listed = [{"what": "Skills", "added": [new[k] for k in new if k not in old],
                       "removed": [old[k] for k in old if k not in new]}]
            listed = [c for c in listed if c["added"] or c["removed"]]
        else:
            listed = list_changes(area, before[area], after[area])
        found += [change for change in listed if without_partial(change, before, after, area)]
    return found


# Files

def private(path, flags):
    return os.open(path, flags, 0o600)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name} is not valid JSON: {error}") from None


def load(folder):
    path, entries = Path(folder) / "history.jsonl", []
    if path.exists():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise ValueError(f"history.jsonl, line {number} is not valid JSON: {error}") from None
    return entries


def append(folder, entries):
    if not entries:
        return
    path = Path(folder) / "history.jsonl"
    unfinished = path.exists() and not path.read_bytes().endswith(b"\n") and path.stat().st_size
    with open(path, "a", encoding="utf-8", opener=private) as file:
        file.write("\n" if unfinished else "")
        file.writelines(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries)


def record(folder, only=None, by="outside", note="", today=None, preview=False):
    folder, today = Path(folder), today or date.today()
    readings = {path.stem: path for path in sorted((folder / "facts").glob("*.json"))}
    if not readings:
        raise ValueError(f"{folder / 'facts'} has no readings. Read the profiles first.")
    unknown = set(only or []) - set(readings)
    if unknown:
        raise ValueError(f'No reading for {", ".join(sorted(unknown))}. There are: {", ".join(readings)}.')

    kept, entries, latest = folder / "last-read", [], {}
    for source in only or readings:
        facts = read_json(readings[source])
        if facts.get("status", "read") != "read":
            continue
        latest[source] = facts
        if not (kept / f"{source}.json").exists():
            continue
        try:
            found = changes(read_json(kept / f"{source}.json"), facts)
        except (KeyError, TypeError, ValueError) as error:
            reason = f"missing {error}" if isinstance(error, KeyError) else error
            raise ValueError(f"Could not compare {source}.json with its last reading: {reason}") from None
        label = facts.get("label") or source.capitalize()
        entries += [{"date": today.isoformat(), "source": source, "label": label, "by": by, **change,
                     **({"note": note} if note else {})} for change in found]

    if preview:
        return entries
    # Save the history first. If this stops halfway, a change may be listed twice but is never lost.
    append(folder, entries)
    kept.mkdir(mode=0o700, exist_ok=True)
    for source, facts in latest.items():
        with open(kept / f"{source}.json", "w", encoding="utf-8", opener=private) as file:
            json.dump(facts, file, indent=2, ensure_ascii=False)
    return entries


def show(entries):
    blocks = []
    for entry in entries:
        heading = [entry.get("date"), entry.get("label") or entry.get("source"), entry.get("what"), WHO.get(entry.get("by"))]
        lines = [" · ".join(filter(None, heading))]
        for field in ("old", "new", "added", "removed", "note"):
            value = entry.get(field)
            if value:
                lines.append(f'  {field.capitalize() + ":":<10}{", ".join(value) if isinstance(value, list) else value}')
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or "No changes recorded."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--folder", default=HOME, help=f"where the data is kept (default: {HOME})")
    commands = parser.add_subparsers(dest="command", required=True)

    recording = commands.add_parser("record", help="save what changed since the last reading")
    recording.add_argument("--source", action="append", help="only this profile; can be repeated")
    recording.add_argument("--by", choices=WHO, default="outside")
    recording.add_argument("--preview", action="store_true", help="show the changes without saving them")
    adding = commands.add_parser("add", help="save one change by hand")
    adding.add_argument("--source", required=True)
    adding.add_argument("--label", help="the profile's name, if it isn't the same as its id")
    adding.add_argument("--what", required=True)
    adding.add_argument("--old")
    adding.add_argument("--new")
    adding.add_argument("--added", action="append")
    adding.add_argument("--removed", action="append")
    adding.add_argument("--by", choices=WHO, default="claude")
    for command in (recording, adding):
        command.add_argument("--note", default="")
        command.add_argument("--date", type=date.fromisoformat, default=None)
    showing = commands.add_parser("show", help="print the history, oldest first")
    showing.add_argument("--source", action="append", help="only this profile; can be repeated")
    showing.add_argument("--since", type=date.fromisoformat, help="leave out anything before this day")
    args = parser.parse_args(argv)
    folder = Path(args.folder).expanduser()

    try:
        if args.command == "record":
            entries = record(folder, args.source, args.by, args.note, args.date, args.preview)
        elif args.command == "add":
            change = {k: v for k in ("old", "new", "added", "removed") if (v := getattr(args, k))}
            if not change:
                raise ValueError("Say what changed with --old, --new, --added or --removed.")
            entries = [{"date": (args.date or date.today()).isoformat(), "source": args.source,
                        "label": args.label or args.source, "by": args.by, "what": args.what, **change,
                        **({"note": args.note} if args.note else {})}]
            append(folder, entries)
        else:
            entries = [e for e in load(folder) if (not args.source or e.get("source") in args.source)
                       and (not args.since or e.get("date", "") >= args.since.isoformat())]
    except (OSError, ValueError) as error:
        print(f"history.py: {error}", file=sys.stderr)
        return 2
    print(show(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
