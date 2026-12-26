#!/usr/bin/env python3
"""Compare a resume with online profiles and list where they disagree.

    compare.py FACTS_DIR [--settings FILE] [--previous FILE] [--json FILE] [--today YYYY-MM-DD]

FACTS_DIR holds resume.json and one JSON file per profile (see references/facts.md). The report
is printed as Markdown. --json also saves it as data, which the next run can take as --previous.
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date
from fnmatch import fnmatch
from pathlib import Path

HIGH, MEDIUM, LOW = "high", "medium", "low"
STATUSES = {
    "read": "read",
    "off": "switched off",
    "not_found": "no profile found",
    "signed_out": "not signed in",
    "blocked": "blocked by the site",
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PRESENT = (9999, 12)

LEGAL = set("inc incorporated ltd limited llc corp corporation co company gmbh pte plc bv".split())
SELF_EMPLOYED = {"self employed", "selfemployed", "freelance", "freelancer", "independent",
                 "independent consultant", "independent consulting", "independent contractor"}
RANKS = set("intern junior senior lead leader principal staff head chief director manager vp "
            "founder cofounder architect cto ceo".split())
SKILL_NAMES = {
    "amazon web services": "aws", "amazon web services aws": "aws", "google cloud": "gcp",
    "google cloud platform": "gcp", "google cloud platform gcp": "gcp", "microsoft azure": "azure",
    "k8s": "kubernetes", "postgres": "postgresql", "js": "javascript", "ts": "typescript",
    "golang": "go", "restful apis": "rest api", "rest apis": "rest api", "restful api": "rest api",
    "agile methodologies": "agile", "responsive design": "responsive web design",
    "large language models": "llm", "large language models llm": "llm", "llm apis": "llm",
}
COUNTRIES = {"ph": "philippines", "us": "united states", "usa": "united states", "uk": "united kingdom",
             "nz": "new zealand", "uae": "united arab emirates", "sg": "singapore"}


# Text

def words(text):
    text = str(text or "").lower().replace("&", " and ").replace("c++", "cplusplus").replace("c#", "csharp")
    return re.findall(r"[^\W_]+", text)


def slug(text):
    return "-".join(words(text))[:60]


def similar(a, b):
    """Whether two names mean the same thing, allowing for one being a shorter form.

    0.85 keeps "AWS Certified Solutions Architect – Associate" apart from "– Professional".
    """
    skip = {"the", "a", "an", "and", "of", "for", "to", "from", "in", "with"}
    x, y = set(words(a)) - skip, set(words(b)) - skip
    if not x or not y:
        return False
    shared = len(x & y)
    return x == y or (shared / min(len(x), len(y)) >= 0.85 and shared / len(x | y) >= 0.4)


def company_key(name):
    parts = [w for w in words(re.sub(r"\.(com|org|net|io|co)\b", "", str(name).lower())) if w not in LEGAL]
    return "selfemployed" if " ".join(parts) in SELF_EMPLOYED else "".join(parts)


def same_company(a, b):
    x, y = company_key(a), company_key(b)
    return bool(x and y) and (x == y or (min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x))))


def role_parts(title):
    """Splits "Senior Engineer | Cloud Lead" into sets of words, with spellings evened out."""
    text = str(title or "").lower()
    text = re.sub(r"full[\s-]*stack", "fullstack", text)
    text = re.sub(r"(front|back)[\s-]*end", r"\1end", text)
    text = re.sub(r"\bsr\b\.?", "senior", text)
    text = re.sub(r"\bjr\b\.?", "junior", text)
    text = re.sub(r"\bco[\s-]*founder\b", "cofounder", text)
    parts = re.split(r"[|/·•,;–—]|\s-\s|\s&\s|\sand\s|\sat\s", text)
    return [set(words(p)) for p in parts if words(p)]


def same_role(a, b):
    """Extra detail such as "AWS" is fine. A different rank or a different job is not."""
    return a == b or ((a < b or b < a) and not ((a ^ b) & RANKS))


def role_matches(theirs, ours):
    ours = [part for title in ours for part in role_parts(title)]
    return any(same_role(t, o) for t in role_parts(theirs) for o in ours)


def skill_key(name):
    text = " ".join(words(re.sub(r"\.js\b", "", str(name).lower())))
    return SKILL_NAMES.get(text, text)


def place(text):
    return set(" ".join(COUNTRIES.get(w, w) for w in words(text)).split())


def link_key(url):
    return re.sub(r"^(https?://)?(www\.)?", "", str(url).strip().lower()).split("?")[0].rstrip("/")


def degree_key(text):
    text = re.sub(r"\bb\.?\s?sc?\b\.?", "bachelor science", str(text).lower())
    text = re.sub(r"\bm\.?\s?sc?\b\.?", "master science", text)
    return {w.removesuffix("s") if w in ("bachelors", "masters") else w for w in words(text)} - {"of", "in"}


# Dates: (year, month), where the month is None if only the year is known

def parse_date(value):
    if value in (None, ""):
        return None
    if str(value).lower() in ("present", "now", "current"):
        return PRESENT
    match = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-\d{2})?", str(value))
    if not match or (match[2] and not 1 <= int(match[2]) <= 12):
        raise ValueError(f'"{value}" is not a date. Use "2024-06", "2024" or "present".')
    return int(match[1]), int(match[2]) if match[2] else None


def show_date(d):
    if d is None:
        return "not shown"
    if d == PRESENT:
        return "Present"
    return f"{MONTHS[d[1] - 1]} {d[0]}" if d[1] else str(d[0])


def index(d, default_month):
    return d[0] * 12 + (d[1] or default_month) - 1


def date_gap(a, b):
    """Months apart, compared only as precisely as both sides allow. None if either is unknown."""
    if a is None or b is None:
        return None
    if a[1] is None or b[1] is None:
        return abs(a[0] - b[0]) * 12
    return abs(index(a, 1) - index(b, 1))


def date_severity(a, b, gap):
    return HIGH if PRESENT in (a, b) or gap >= 3 else MEDIUM


# Jobs

def read_jobs(facts):
    jobs = []
    for job in facts.get("jobs") or []:
        jobs.append({**job, "from": parse_date(job.get("start")), "to": parse_date(job.get("end"))})
    return jobs


def span(job):
    start = index(job["from"], 1) if job["from"] else None
    end = index(job["to"], 12) if job["to"] else None
    start = end if start is None else start
    return (0, 0) if start is None else (start, start if end is None else end)


def merge(jobs):
    starts = [j["from"] for j in jobs if j["from"]]
    ends = [j["to"] for j in jobs if j["to"]]
    return {
        "company": jobs[0]["company"],
        "titles": [j["title"] for j in jobs if j.get("title")],
        "from": min(starts, key=lambda d: index(d, 1), default=None),
        "to": max(ends, key=lambda d: index(d, 12), default=None),
        "location": next((j["location"] for j in jobs if j.get("location")), None),
    }


def stints(jobs):
    """Joins back-to-back roles at one employer, because profiles often list them as one job."""
    groups = []
    for job in sorted(jobs, key=span):
        for group in groups:
            if not same_company(group[-1]["company"], job["company"]):
                continue
            end, start = max((j["to"] for j in group if j["to"]), default=None), job["from"]
            if not end or not start:
                continue
            precise = end[1] and start[1]
            if index(start, 1) <= index(end, 12) + 1 if precise else start[0] <= end[0]:
                group.append(job)
                break
        else:
            groups.append([job])
    return [merge(group) for group in groups]


def pair_jobs(ours, theirs):
    """Gives each job on the profile to the resume job at the same company that it overlaps most."""
    pairs, extra = defaultdict(list), []
    for job in theirs:
        options = [i for i, own in enumerate(ours) if same_company(own["company"], job["company"])]
        if not options:
            extra.append(job)
            continue
        start, end = span(job)

        def overlap(i):
            own_start, own_end = span(ours[i])
            return min(end, own_end) - max(start, own_start)

        pairs[max(options, key=overlap)].append(job)
    return pairs, extra


# Comparing

class Comparison:
    def __init__(self, resume, today=None, career_start=None):
        self.resume = resume
        self.today = today or date.today()
        starts = [parse_date(j.get("start")) for j in resume.get("jobs") or []]
        self.career_start = parse_date(career_start) or min(filter(None, starts), key=lambda d: index(d, 1), default=None)
        self.findings = []
        self.agreed = defaultdict(set)
        self.site = {}

    def add(self, source, area, kind, severity, what, ours, theirs, item="", field="", fix=""):
        key = ":".join(filter(None, [area, slug(item), field]))
        self.findings.append({
            "id": f"{source}:{key}", "key": key, "source": source, "area": area, "kind": kind,
            "severity": severity, "what": what, "resume": ours, "profile": theirs, "fix": fix,
        })

    def agree(self, source, area, item="", field=""):
        self.agreed[":".join(filter(None, [area, slug(item), field]))].add(self.site.get(source, source))

    def check(self, source, same, area, severity, what, ours, theirs, item="", field="", fix=""):
        if same:
            self.agree(source, area, item, field)
        else:
            self.add(source, area, "differs", severity, what, ours, theirs, item, field, fix)

    def up_to_date(self, source, facts):
        """Checks one page, or the resume itself, against today's date. Returns a row for the report."""
        now = self.today.year * 12 + self.today.month - 1
        row = {"source": source, "currentJob": None, "years": None, "pageYear": None}

        claim = facts.get("yearsExperience")
        if claim and self.career_start:
            count, actual = int(re.search(r"\d+", str(claim))[0]), (now - index(self.career_start, 1)) // 12
            # "10+" is still true after 12 years. A plain "10" isn't, and neither is a claim of 15.
            fine = count == actual or (count < actual and "+" in str(claim))
            row["years"] = {"shown": str(claim), "ok": fine}
            if not fine:
                self.add(source, "years", "outdated", MEDIUM, "Years of experience",
                         f"{actual} years since {show_date(self.career_start)}", str(claim), fix=f'Change to "{actual}+"')

        shown = facts.get("pageYear")
        if shown:
            fine = int(shown) == self.today.year
            row["pageYear"] = {"shown": str(shown), "ok": fine}
            if not fine:
                self.add(source, "page-year", "outdated", MEDIUM, "Year on the page", f"It is {self.today.year} now",
                         str(shown), fix=f'Change to "{self.today.year}"')

        if facts.get("jobs") is not None and "jobs" not in facts.get("partial", []):
            def current(f):
                return [j["company"] for j in f.get("jobs") or [] if parse_date(j.get("end")) == PRESENT]

            here, expected = current(facts), current(self.resume)
            row["currentJob"] = {"shown": ", ".join(dict.fromkeys(here)) or "none", "ok": bool(here) == bool(expected)
                                 and all(any(same_company(h, e) for e in expected) for h in here)}

        for area, field, label in (("jobs", "start", "company"), ("certifications", "date", "name")):
            for entry in facts.get(area) or []:
                d = parse_date(entry.get(field))
                if d and d != PRESENT and index(d, 1) > now:
                    self.add(source, "future", "outdated", HIGH, f"{entry[label]}: date is in the future",
                             f"Today is {show_date((self.today.year, self.today.month))}", show_date(d), entry[label],
                             fix="Check this date")
        for url in facts.get("brokenLinks") or []:
            self.add(source, "broken-link", "outdated", HIGH, "Link doesn't open", "should open", url, link_key(url),
                     fix="Update or remove the link")
        return row

    def profile(self, source, facts):
        self.site[source] = facts.get("partOf", source)
        self.basics(source, facts)
        self.jobs(source, facts)
        self.certifications(source, facts)
        self.education(source, facts)
        self.skills(source, facts)

    def basics(self, source, facts):
        mine = self.resume

        def both(field):
            return mine.get(field) and facts.get(field)

        if both("name"):
            self.check(source, words(mine["name"]) == words(facts["name"]), "name", HIGH, "Name",
                       mine["name"], facts["name"])
        if both("headline"):
            role = re.split(r"[|·•,]", mine["headline"])[0].strip()
            self.check(source, role_matches(facts["headline"], [role]), "headline", MEDIUM,
                       "Headline", mine["headline"], facts["headline"], fix=f'Use "{role}"')
        if both("location"):
            x, y = place(mine["location"]), place(facts["location"])
            self.check(source, x <= y or y <= x, "location", MEDIUM, "Location",
                       mine["location"], facts["location"])
        if both("email"):
            self.check(source, mine["email"].strip().lower() == facts["email"].strip().lower(),
                       "email", HIGH, "Email", mine["email"], facts["email"])
        if both("phone"):
            # The last nine digits skip the country code and a leading zero.
            x, y = (re.sub(r"\D", "", str(p))[-9:] for p in (mine["phone"], facts["phone"]))
            self.check(source, x == y, "phone", HIGH, "Phone", mine["phone"], facts["phone"])
        outdated = any(f["source"] in (source, "resume") and f["key"] == "years" for f in self.findings)
        if both("yearsExperience") and not outdated:
            x, y = (int(re.search(r"\d+", str(v))[0]) for v in (mine["yearsExperience"], facts["yearsExperience"]))
            self.check(source, x == y, "years", MEDIUM, "Years of experience", str(mine["yearsExperience"]), str(facts["yearsExperience"]))
        for kind, url in (facts.get("links") or {}).items():
            own = (mine.get("links") or {}).get(kind)
            if own and url:
                self.check(source, link_key(own) == link_key(url), "link", MEDIUM,
                           f"{kind.capitalize()} link", own, url, kind)

    def check_date(self, source, area, severity, what, ours, theirs, item, field):
        gap = date_gap(ours, theirs)
        # "2019" fits both March and April 2019, so a match by year alone doesn't back either side.
        if gap or (gap == 0 and ours[1] and theirs[1]):
            self.check(source, gap == 0, area, severity or date_severity(ours, theirs, gap), what,
                       show_date(ours), show_date(theirs), item, field)

    def jobs(self, source, facts):
        if facts.get("jobs") is None or self.resume.get("jobs") is None:
            return
        ours = stints(read_jobs(self.resume))
        pairs, extra = pair_jobs(ours, read_jobs(facts))
        for i, own in enumerate(ours):
            item = f'{own["company"]} {own["from"][0] if own["from"] else ""}'
            label = own["company"]
            period = f'{show_date(own["from"])} – {show_date(own["to"])}'
            if i not in pairs:
                if "jobs" not in facts.get("partial", []):
                    self.add(source, "job", "missing", MEDIUM, f"{label}: job not listed",
                             f'{", ".join(own["titles"])}, {period}', "not listed", item)
                continue
            job = merge(pairs[i])
            for field, word in (("from", "start"), ("to", "end")):
                self.check_date(source, "job", None, f"{label}: {word} date", own[field], job[field], item, word)
            if own["titles"] and job["titles"]:
                self.check(source, all(role_matches(t, own["titles"]) for t in job["titles"]), "job",
                           MEDIUM, f"{label}: job title", " / ".join(own["titles"]),
                           " / ".join(job["titles"]), item, "title")
            if own["location"] and job["location"]:
                x, y = place(own["location"]), place(job["location"])
                self.check(source, bool(x & y) or "remote" in x | y, "job", LOW,
                           f"{label}: location", own["location"], job["location"], item, "location")
        for job in extra:
            self.add(source, "job", "extra", MEDIUM, f'{job["company"]}: job not on the resume', "not listed",
                     f'{job.get("title") or "No title"}, {show_date(job["from"])} – {show_date(job["to"])}',
                     f'{job["company"]} {job["from"][0] if job["from"] else ""}')

    def certifications(self, source, facts):
        mine, theirs = self.resume.get("certifications"), facts.get("certifications")
        if mine is None or theirs is None:
            return
        left = list(theirs)
        for own in mine:
            match = next((c for c in left if words(c["name"]) == words(own["name"])), None) or next(
                (c for c in left if similar(c["name"], own["name"])), None)
            if not match:
                if "certifications" not in facts.get("partial", []):
                    self.add(source, "certification", "missing", MEDIUM,
                             f'{own["name"]}: certification not listed',
                             ", ".join(filter(None, [own.get("issuer"), show_date(parse_date(own.get("date")))])),
                             "not listed", own["name"])
                continue
            left.remove(match)
            for field, word in (("date", "issue date"), ("expires", "expiry date")):
                self.check_date(source, "certification", MEDIUM, f'{own["name"]}: {word}', parse_date(own.get(field)),
                                parse_date(match.get(field)), own["name"], field)
        # A resume rarely lists every short course, so these are one minor finding.
        if left:
            self.add(source, "certifications", "extra", LOW, "Certifications not on the resume", "not listed",
                     "; ".join(c["name"] for c in left), field="extra")

    def education(self, source, facts):
        mine, theirs = self.resume.get("education"), facts.get("education")
        if mine is None or theirs is None:
            return
        left = list(theirs)
        for own in mine:
            match = next((e for e in left if similar(e["school"], own["school"])), None)
            if not match:
                if "education" not in facts.get("partial", []):
                    self.add(source, "education", "missing", MEDIUM, f'{own["school"]}: not listed',
                             own.get("degree") or "listed", "not listed", own["school"])
                continue
            left.remove(match)
            if own.get("degree") and match.get("degree"):
                x, y = degree_key(own["degree"]), degree_key(match["degree"])
                self.check(source, x <= y or y <= x, "education", MEDIUM, f'{own["school"]}: degree',
                           own["degree"], match["degree"], own["school"], "degree")
            for field in ("start", "end"):
                self.check_date(source, "education", MEDIUM, f'{own["school"]}: {field} date', parse_date(own.get(field)),
                                parse_date(match.get(field)), own["school"], field)
        for entry in left:
            self.add(source, "education", "extra", MEDIUM, f'{entry["school"]}: not on the resume', "not listed",
                     entry.get("degree") or "listed", entry["school"])

    def skills(self, source, facts):
        if not self.resume.get("skills") or not facts.get("skills"):
            return
        mine = {skill_key(s): s for s in self.resume["skills"]}
        theirs = {skill_key(s): s for s in facts["skills"]}
        missing = [name for key, name in mine.items() if key not in theirs]
        extra = [name for key, name in theirs.items() if key not in mine]
        if missing and "skills" not in facts.get("partial", []):
            self.add(source, "skills", "missing", LOW, "Skills not listed", ", ".join(missing), "not listed",
                     field="missing")
        if extra:
            self.add(source, "skills", "extra", LOW, "Skills not on the resume", "not listed", ", ".join(extra),
                     field="extra")

    def question_resume(self):
        """If more places give the same other answer than back the resume, the resume may be the wrong one."""
        votes = defaultdict(lambda: defaultdict(set))
        for f in self.findings:
            if f["kind"] in ("differs", "extra") and f["area"] not in ("skills", "certifications"):
                answer = f["profile"] if f["kind"] == "differs" else "extra"
                votes[f["key"]][answer].add(self.site.get(f["source"], f["source"]))
        for f in self.findings:
            count = len(votes[f["key"]][f["profile"] if f["kind"] == "differs" else "extra"])
            f["checkResume"] = f["source"] == "resume" or count > len(self.agreed[f["key"]]) + 1


def certificate_expiry(facts, today):
    """Certificates that have expired or will within 120 days, wherever the date is shown."""
    now, seen, notes = today.year * 12 + today.month - 1, [], []
    for f in facts:
        for cert in f.get("certifications") or []:
            expires = parse_date(cert.get("expires"))
            if not expires or expires == PRESENT or any(similar(cert["name"], s) for s in seen):
                continue
            left = index(expires, 12) - now
            if left <= 4:
                seen.append(cert["name"])
                notes.append(f'{cert["name"]} {"expired in" if left < 0 else "expires in"} {show_date(expires)}.')
    return notes


def issues(findings):
    """One finding per numbered issue, with the names of all the places that have it."""
    grouped = defaultdict(list)
    for f in findings:
        grouped[f["number"]].append(f)
    return [{**group[0], "label": ", ".join(dict.fromkeys(f["label"] for f in group))} for group in grouped.values()]


def verdict(findings, many):
    counted = [f for f in issues(findings) if f["severity"] != LOW]
    if not findings:
        return "In sync"
    if not counted:
        return "Only minor differences"
    important = sum(f["severity"] == HIGH for f in counted)
    return "Many mismatches" if len(counted) >= many or important >= 3 else "A few mismatches"


def suggestion(f):
    if f["checkResume"] and f["source"] != "resume":
        return "Check which is right: these profiles agree with each other"
    if f["fix"]:
        return f["fix"]
    if f["kind"] == "missing":
        return "Add it to the profile"
    if f["kind"] == "extra":
        return "Add it to the resume, or remove it here"
    return f'Change to "{f["resume"]}"'


def compare(facts_dir, settings=None, previous=None, today=None):
    settings, today = settings or {}, today or date.today()
    folder = Path(facts_dir)
    if not (folder / "resume.json").exists():
        raise ValueError(f"{folder} has no resume.json. Read the resume first.")
    loaded = {}
    for path in sorted(folder.glob("*.json")):
        try:
            loaded[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"{path.name} is not valid JSON: {error}") from None
    resume = loaded.pop("resume")

    order = [s["id"] for s in settings.get("sources", [])]
    names = {s["id"]: s.get("label", s["id"]) for s in settings.get("sources", [])}
    names.update({k: v["label"] for k, v in loaded.items() if v.get("label")})
    ids = [i for i in order if i in loaded] + [i for i in loaded if i not in order]
    names["resume"] = "Resume"
    checked, unchecked = [], []
    comparison = Comparison(resume, today, settings.get("careerStart"))
    current = [comparison.up_to_date("resume", resume)]
    for source in ids:
        status = loaded[source].get("status", "read")
        if status not in STATUSES:
            raise ValueError(f'{source}.json has the unknown status "{status}". Use one of: {", ".join(STATUSES)}.')
        if status != "read":
            unchecked.append((names.get(source, source), STATUSES[status]))
            continue
        checked.append(source)
        try:
            current.append(comparison.up_to_date(source, loaded[source]))
            comparison.profile(source, loaded[source])
        except (KeyError, TypeError, ValueError) as error:
            reason = f"missing {error}" if isinstance(error, KeyError) else error
            raise ValueError(f"Could not compare {source}.json with resume.json: {reason}") from None
    unchecked += [(names[s], "switched off" if not entry.get("enabled", True) else "not read")
                  for entry in settings.get("sources", []) if (s := entry["id"]) not in loaded]
    comparison.question_resume()

    findings, accepted = [], []
    for f in comparison.findings:
        f["label"] = names.get(f["source"], f["source"])
        rule = next((r for r in settings.get("accepted", []) if fnmatch(f["id"], r["match"])
                     and r.get("profile", f["profile"]) == f["profile"]), None)
        if rule:
            accepted.append({**f, "reason": rule.get("reason", "")})
        else:
            findings.append({**f, "suggestion": suggestion(f)})
    rank = {HIGH: 0, MEDIUM: 1, LOW: 2}
    findings.sort(key=lambda f: (not f["checkResume"], rank[f["severity"]], ["resume", *ids].index(f["source"])))
    # The same difference in several places is one issue with one number.
    numbers = {}
    for f in findings:
        f["number"] = numbers.setdefault((f["key"], f["resume"], f["profile"]), len(numbers) + 1)

    before = {f["id"]: f for f in (previous or {}).get("findings", [])}
    now = {f["id"] for f in findings + accepted}
    return {
        "date": today.isoformat(),
        "verdict": verdict(findings, settings.get("manyMismatches", 5)),
        "checked": [names.get(s, s) for s in checked],
        "checkedIds": checked,
        "notChecked": [{"label": label, "why": why} for label, why in unchecked],
        "findings": findings,
        "accepted": accepted,
        "upToDate": [{**row, "label": names.get(row["source"], row["source"])} for row in current],
        "certificates": certificate_expiry([resume, *(loaded[s] for s in checked)], today),
        "new": sorted({f["number"] for f in findings if f["id"] not in before}) if previous else [],
        # Only count something as fixed if that profile was read this time.
        "fixed": [f'{f["label"]}: {f["what"]}' for i, f in before.items()
                  if i not in now and f["source"] in ["resume", *checked]],
    }


def cell(text):
    return re.sub(r"\s+", " ", str(text)).replace("|", "\\|").strip()


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def markdown(report):
    findings = issues(report["findings"])
    counted = [f for f in findings if f["severity"] != LOW]
    places = {f["label"] for f in report["findings"] if f["severity"] != LOW}
    lines = [f'# Resume check, {report["date"]}', ""]
    detail = f' in {plural(len(places), "place")}' if counted else ""
    important = sum(f["severity"] == HIGH for f in counted)
    lines.append(f'**{report["verdict"]}.** {len(counted)} worth fixing{detail}, {important} of them important, '
                 f'plus {len(findings) - len(counted)} minor.')
    lines += ["", f'Checked: {", ".join(report["checked"]) or "nothing"}.']
    if report["notChecked"]:
        lines.append("Not checked: " + ", ".join(f'{n["label"]} ({n["why"]})' for n in report["notChecked"]) + ".")
    if report["new"]:
        lines.append("New since last time: " + ", ".join(f"#{n}" for n in report["new"]) + ".")
    if report["fixed"]:
        lines.append("Fixed since last time: " + "; ".join(report["fixed"]) + ".")

    sections = [
        ("The resume may be wrong", [f for f in findings if f["checkResume"]]),
        ("Important", [f for f in findings if not f["checkResume"] and f["severity"] == HIGH]),
        ("Worth fixing", [f for f in findings if not f["checkResume"] and f["severity"] == MEDIUM]),
        ("Minor", [f for f in findings if not f["checkResume"] and f["severity"] == LOW]),
    ]
    for title, rows in sections:
        if rows:
            lines += ["", f"## {title}", "", "| # | Where | What | Resume | Profile says | Suggestion |",
                      "| --- | --- | --- | --- | --- | --- |"]
            lines += [f'| {f["number"]} | {cell(f["label"])} | {cell(f["what"])} | {cell(f["resume"])} | '
                      f'{cell(f["profile"])} | {cell(f["suggestion"])} |' for f in rows]
    lines += ["", f'## Up to date for {report["date"][:4]}?', "",
              "| Where | Current job | Years of experience | Year on the page |", "| --- | --- | --- | --- |"]
    for row in report["upToDate"]:
        cells = [f'{"✓" if c["ok"] else "✗"} {cell(c["shown"])}' if (c := row[k]) else "not shown"
                 for k in ("currentJob", "years", "pageYear")]
        lines.append(f'| {cell(row["label"])} | {" | ".join(cells)} |')
    if report["certificates"]:
        lines += ["", "## Certificates to renew", ""] + [f"- {note}" for note in report["certificates"]]
    if report["accepted"]:
        lines += ["", "## Accepted differences", ""]
        lines += [f'- {f["label"]}, {f["what"]}: {f["reason"] or "accepted earlier"}' for f in report["accepted"]]
    return "\n".join(lines) + "\n"


def load_json(path):
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8")) if path else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("facts_dir")
    parser.add_argument("--settings", help="settings.json with sources and accepted differences")
    parser.add_argument("--previous", help="JSON report from the last run")
    parser.add_argument("--json", help="also save the report here as JSON")
    parser.add_argument("--today", type=date.fromisoformat, default=None)
    args = parser.parse_args(argv)

    try:
        report = compare(Path(args.facts_dir).expanduser(), load_json(args.settings),
                         load_json(args.previous), args.today)
    except (OSError, ValueError) as error:
        print(f"compare.py: {error}", file=sys.stderr)
        return 2
    if args.json:
        Path(args.json).expanduser().write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(markdown(report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
