#!/usr/bin/env python3
"""Draws docs/demo.gif from the sample data in examples/. Needs Pillow.

The conversation is written by hand. The report rows come from a real run of compare.py.
"""

import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/resume-sync/scripts"))
from compare import compare, issues, load_json  # noqa: E402

FONTS = "/usr/share/fonts/truetype/"
SIZE, LINE, PAD, TOP = 24, 37, 36, 64
W, ROWS = 1400, 18
H = TOP + ROWS * LINE + 28
REGULAR = ImageFont.truetype(FONTS + "cascadia-code/CascadiaMono.ttf", SIZE)
BOLD = ImageFont.truetype(FONTS + "cascadia-code/CascadiaMono.ttf", SIZE)
REGULAR.set_variation_by_axes([400])
BOLD.set_variation_by_axes([700])
SYMBOLS = ImageFont.truetype(FONTS + "dejavu/DejaVuSansMono.ttf", SIZE)
CELL = REGULAR.getlength("M")

BG, BAR, EDGE = "#14181f", "#1f252f", "#323b49"
COLORS = {"text": "#e4e8ee", "dim": "#8e9aab", "blue": "#7cb7ff", "green": "#6fd08c", "amber": "#f2c063", "red": "#ff8d85"}

frames, times = [], []


def draw(lines, ms):
    """Each line is a list of (text, color) or (text, color, "bold"). The last ROWS lines are shown."""
    image = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(image)
    d.rectangle([0, 0, W, 44], fill=BAR)
    d.line([0, 44, W, 44], fill=EDGE)
    for i, color in enumerate(("#ff6b60", "#f5bd4f", "#61c454")):
        d.ellipse([22 + i * 26, 15, 36 + i * 26, 29], fill=color)
    title = "resume-sync demo with sample data"
    d.text(((W - REGULAR.getlength(title)) / 2, 7), title, font=REGULAR, fill=COLORS["dim"])
    for row, line in enumerate(lines[-ROWS:]):
        x = PAD
        for text, color, *bold in line:
            for ch in text:
                font = SYMBOLS if ch in "✓✗❯●▌" else BOLD if bold else REGULAR
                d.text((x, TOP + row * LINE), ch, font=font, fill=COLORS[color])
                x += CELL
        assert x <= W - 10, f"Too wide: {''.join(part[0] for part in line)}"
    frames.append(image)
    times.append(ms)


def typed(before, text, after=600):
    for n in range(0, len(text) + 1, 2):
        draw(before + [[("❯ ", "blue"), (text[:n], "text"), ("▌", "dim")]], 60)
    before.append([("❯ ", "blue"), (text, "text", "bold")])
    draw(before, after)


def choices(before, title, options, cursor, hint):
    lines = [[("● ", "blue"), (title, "text", "bold")], []]
    for i, (label, on, note) in enumerate(options):
        here = i == cursor
        box = "" if on is None else "[x] " if on else "[ ] "
        lines.append([("  ❯ " if here else "    ", "blue"), (box, "green" if on else "dim"),
                      (f"{label:<22}", "blue" if here else "text"), (note, "dim")])
    return before + lines + [[], [("  " + hint, "dim")]]


report = compare(ROOT / "examples/facts", load_json(ROOT / "examples/settings.json"), today=date(2026, 12, 26))
found = issues(report["findings"])

# 1. Ask
screen = []
draw([[("❯ ", "blue"), ("▌", "dim")]], 700)
typed(screen, "Check my resume against my online profiles")
screen.append([])

# 2. Switch profiles on and off
options = [["GitHub profile", True, "public page"], ["Personal website", True, "public page"],
           ["LinkedIn", True, "opens in your Chrome"], ["Indeed", True, "opens in your Chrome"],
           ["OnlineJobs.ph", False, "off last time"]]
question = "Which profiles should I check?"
hint = "Space switches a profile on or off, Enter continues"
draw(choices(screen, question, options, 0, hint), 1700)
for cursor in (1, 2, 3):
    draw(choices(screen, question, options, cursor, hint), 260)
options[3][1] = False
draw(choices(screen, question, options, 3, hint), 1500)

# 3. Read
screen += [[("● ", "blue"), ("Reading your resume and 3 profiles", "text", "bold")], []]
for label, note in [("Resume", "Sam Rivera, 4 jobs"), ("GitHub profile", "read"), ("Personal website", "read"),
                    ("LinkedIn", "read in your Chrome")]:
    draw(screen + [[("    … ", "dim"), (label, "dim")]], 420)
    screen.append([("    ✓ ", "green"), (f"{label:<20}", "text"), (note, "dim")])
for note in report["notChecked"]:
    screen.append([("    - ", "dim"), (f'{note["label"]:<20}{note["why"]}', "dim")])
draw(screen, 1300)

# 4. Report, from the real comparison
screen = [[("● ", "blue"), (report["verdict"], "amber", "bold"), (f": {len(found)} things to look at", "text", "bold")], []]
screen.append([(f'  {"#":<3}{"Where":<19}{"What":<22}{"Resume":<28}{"Profile says"}', "dim")])
SHORT = {"Personal website, LinkedIn": "Website, LinkedIn", "It is 2026 now": "2026 now",
         "Northwind Traders: end date": "Northwind: end date"}
for f in found:
    color = "amber" if f["checkResume"] else "red" if f["severity"] == "high" else "text"
    where, what, ours, theirs = (SHORT.get(v, v) for v in (f["label"], f["what"], f["resume"], f["profile"]))
    screen.append([(f'  {f["number"]:<3}', color, "bold"), (f"{where:<19}{what:<22}", "text"),
                   (f"{ours:<28}", "green"), (theirs.replace("https://", ""), color)])
    draw(screen, 480)
screen += [[], [("  #1: two profiles agree with each other, so the resume may be the one that's wrong.", "amber")]]
draw(screen, 3600)

# 5. Current year
screen += [[], [("  Up to date for 2026?", "text", "bold")]]
for row in report["upToDate"]:
    line = [(f'  {row["label"]:<20}', "text")]
    for key, name in (("currentJob", "current job"), ("years", "experience"), ("pageYear", "year")):
        value = row[key]
        mark, color = ("-", "dim") if not value else ("✓", "green") if value["ok"] else ("✗", "red")
        line += [(mark + " ", color), (f"{name:<16}", "text" if value else "dim")]
    screen.append(line)
draw(screen, 3600)

# 6. Ask before fixing
screen = []
answers = [["Everything", None, "I'll ask you about #1 first"], ["Only important ones", None, "#2 and #3"],
           ["Let me pick", None, ""], ["Nothing for now", None, "just keep the report"]]
draw(choices(screen, "What should I fix?", answers, 0, "Nothing changes until you choose"), 2000)
draw(choices(screen, "What should I fix?", answers, 1, "Nothing changes until you choose"), 1500)
screen = [[("● ", "blue"), ("What should I fix? ", "text", "bold"), ("Only important ones", "blue")], [],
          [("● ", "blue"), ("Here is exactly what will change:", "text", "bold")], [],
          [("  GitHub profile", "text"), ("   website link", "dim")],
          [("    - https://old.example.com", "red")], [("    + https://example.com", "green")], [],
          [("  LinkedIn", "text"), ("         Northwind Traders", "dim")],
          [("    - Senior Software Engineer, ended Feb 2024", "red")],
          [("    + Cloud Engineer, Mar 2024 to Present", "green")], []]
draw(screen, 2600)
typed(screen, "Yes, go ahead", 900)
screen += [[], [("  ✓ ", "green"), ("GitHub profile updated", "text")]]
draw(screen, 700)
screen.append([("  ✓ ", "green"), ("LinkedIn updated, without notifying your network", "text")])
draw(screen, 700)
screen.append([("  ✓ ", "green"), ("Read both pages again: they match your resume now", "text", "bold")])
draw(screen, 4500)

palette = Image.new("RGB", (W, H * 3))
for i, frame in enumerate((frames[len(frames) // 2], frames[-1], frames[-20])):
    palette.paste(frame, (0, H * i))
palette = palette.quantize(48)
small = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
out = ROOT / "docs/demo.gif"
small[0].save(out, save_all=True, append_images=small[1:], duration=times, loop=0, optimize=True)
print(f"{out.name}: {len(frames)} frames, {sum(times) / 1000:.0f} s, {out.stat().st_size / 1024:.0f} KB")
if len(sys.argv) > 1:
    for i, frame in enumerate(frames):
        if times[i] >= 1300:
            frame.save(Path(sys.argv[1]) / f"{i:03}.png")
