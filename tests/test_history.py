import copy
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "skills/resume-sync/scripts"
sys.path.insert(0, str(SCRIPTS))
import history as h  # noqa: E402

LINKEDIN = {
    "label": "LinkedIn",
    "status": "read",
    "headline": "Senior Full-Stack Engineer",
    "email": "sam@example.com",
    "phone": "+63 900 000 0000",
    "links": {"website": "https://example.com"},
    "jobs": [
        {"company": "Fabrikam", "title": "Software Engineer", "start": "2019-03", "end": "2022-05", "location": "Singapore"},
        {"company": "Puzzle League", "title": "Programmer", "start": "2015-10", "end": "2019-02"},
    ],
    "certifications": [{"name": "Terraform: The Complete Guide", "issuer": "Udemy", "date": "2024-02"}],
    "skills": ["React", "Music", "REST APIs"],
}
TODAY = date(2026, 1, 15)


def edited(**fields):
    return {**copy.deepcopy(LINKEDIN), **fields}


class ChangesTest(unittest.TestCase):
    def changes(self, **fields):
        return h.changes(LINKEDIN, edited(**fields))

    def test_the_same_page_has_no_changes(self):
        self.assertEqual(self.changes(), [])

    def test_an_edited_field_keeps_the_old_and_new_text(self):
        self.assertEqual(self.changes(headline="Staff Engineer"),
                         [{"what": "Headline", "old": "Senior Full-Stack Engineer", "new": "Staff Engineer"}])

    def test_an_edited_link_names_the_link(self):
        self.assertEqual(self.changes(links={"website": "https://sam.example.com"}),
                         [{"what": "Website link", "old": "https://example.com", "new": "https://sam.example.com"}])

    def test_skills_list_what_was_added_and_removed(self):
        self.assertEqual(self.changes(skills=["Python", "React", "REST APIs"]),
                         [{"what": "Skills", "added": ["Python"], "removed": ["Music"]}])

    def test_reading_the_same_thing_in_another_style_is_not_a_change(self):
        self.assertEqual(self.changes(phone="+639000000000", email="Sam@Example.com", links={"website": "example.com/"},
                                      skills=["REST APIs", "react.js", "Music"]), [])

    def test_a_field_missing_from_one_reading_is_not_a_change(self):
        shorter = edited()
        del shorter["skills"], shorter["email"], shorter["links"], shorter["jobs"][0]["location"]
        self.assertEqual(h.changes(LINKEDIN, shorter), [])
        self.assertEqual(h.changes(shorter, LINKEDIN), [])

    def test_a_partial_list_does_not_make_entries_look_removed_or_added(self):
        shorter = edited(skills=["React"], partial=["skills"])
        self.assertEqual(h.changes(LINKEDIN, shorter), [])
        self.assertEqual(h.changes(shorter, LINKEDIN), [])

    def test_an_edited_job_date_names_the_job(self):
        jobs = copy.deepcopy(LINKEDIN["jobs"])
        jobs[1]["end"] = "2019-03"
        self.assertEqual(self.changes(jobs=jobs),
                         [{"what": "Puzzle League, Programmer: end date", "old": "Feb 2019", "new": "Mar 2019"}])

    def test_a_new_title_at_the_same_job_is_an_edit(self):
        jobs = copy.deepcopy(LINKEDIN["jobs"])
        jobs[0]["title"] = "Lead Engineer"
        self.assertEqual(self.changes(jobs=jobs),
                         [{"what": "Fabrikam, Software Engineer: job title", "old": "Software Engineer", "new": "Lead Engineer"}])

    def test_a_new_job_is_added(self):
        job = {"company": "Northwind Traders", "title": "Cloud Engineer", "start": "2024-03", "end": "present"}
        self.assertEqual(self.changes(jobs=[job, *LINKEDIN["jobs"]]),
                         [{"what": "Jobs", "added": ["Cloud Engineer, Northwind Traders, Mar 2024 – Present"], "removed": []}])

    def test_a_second_stint_at_one_company_is_not_mixed_up_with_the_first(self):
        first = {"company": "Fabrikam", "title": "Engineer", "start": "2015-01", "end": "2016-01"}
        second = {"company": "Fabrikam", "title": "Engineer", "start": "2019-01", "end": "2020-01"}
        later = {**second, "end": "2020-06"}
        self.assertEqual(h.changes({"jobs": [first, second]}, {"jobs": [later, first]}),
                         [{"what": "Fabrikam, Engineer: end date", "old": "Jan 2020", "new": "Jun 2020"}])

    def test_certifications_are_added_and_removed_by_name(self):
        new = {"name": "AWS Certified Solutions Architect", "issuer": "Amazon Web Services", "date": "2025-01"}
        self.assertEqual(self.changes(certifications=[new]), [{
            "what": "Certifications",
            "added": ["AWS Certified Solutions Architect, Amazon Web Services, Jan 2025"],
            "removed": ["Terraform: The Complete Guide, Udemy, Feb 2024"],
        }])


class FolderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / "facts").mkdir()

    def read(self, source="linkedin", **fields):
        (self.folder / "facts" / f"{source}.json").write_text(json.dumps(edited(**fields)), encoding="utf-8")

    def record(self, **options):
        return h.record(self.folder, today=TODAY, **options)

    def run_script(self, *args):
        return subprocess.run([sys.executable, SCRIPTS / "history.py", "--folder", self.folder, *args],
                              capture_output=True, text=True, encoding="utf-8")


class RecordTest(FolderTest):
    def test_the_first_reading_is_a_starting_point_not_a_change(self):
        self.read()
        self.assertEqual(self.record(), [])
        self.assertTrue((self.folder / "last-read/linkedin.json").exists())

    def test_a_change_is_saved_with_the_place_the_date_and_who_made_it(self):
        self.read()
        self.record()
        self.read(headline="Staff Engineer")
        entry = {"date": "2026-01-15", "source": "linkedin", "label": "LinkedIn", "by": "claude", "what": "Headline",
                 "old": "Senior Full-Stack Engineer", "new": "Staff Engineer"}
        self.assertEqual(self.record(by="claude"), [entry])
        self.assertEqual(h.load(self.folder), [entry])

    def test_recording_twice_saves_a_change_once(self):
        self.read()
        self.record()
        self.read(headline="Staff Engineer")
        self.record()
        self.assertEqual(self.record(), [])
        self.assertEqual(len(h.load(self.folder)), 1)

    def test_a_preview_shows_the_changes_without_saving_anything(self):
        self.read()
        self.record()
        self.read(headline="Staff Engineer")
        kept = (self.folder / "last-read/linkedin.json").read_text(encoding="utf-8")
        self.assertIn("Staff Engineer", self.run_script("record", "--preview").stdout)
        self.assertEqual(h.load(self.folder), [])
        self.assertEqual((self.folder / "last-read/linkedin.json").read_text(encoding="utf-8"), kept)

    def test_a_blocked_page_keeps_the_last_good_reading(self):
        self.read()
        self.record()
        (self.folder / "facts/linkedin.json").write_text('{"status": "blocked"}', encoding="utf-8")
        self.assertEqual(self.record(), [])
        self.read(headline="Staff Engineer")
        self.assertEqual(len(self.record()), 1)

    def test_one_profile_can_be_recorded_without_the_others(self):
        for source in ("linkedin", "website"):
            self.read(source)
        self.record()
        for source in ("linkedin", "website"):
            self.read(source, headline="Staff Engineer")
        self.assertEqual([e["source"] for e in self.record(only=["linkedin"], by="claude")], ["linkedin"])
        self.assertEqual([(e["source"], e["by"]) for e in self.record()], [("website", "outside")])

    def test_earlier_entries_are_never_rewritten(self):
        path = self.folder / "history.jsonl"
        path.write_text('{"date": "2025-12-01", "source": "website", "what": "Headline"}', encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        h.append(self.folder, [{"date": "2026-01-15", "source": "linkedin", "what": "Headline"}])
        self.assertTrue(path.read_text(encoding="utf-8").startswith(before + "\n"))
        self.assertEqual(len(h.load(self.folder)), 2)

    @unittest.skipIf(sys.platform == "win32", "Windows has no such permissions")
    def test_only_the_user_can_read_the_files(self):
        self.read()
        self.record()
        self.read(headline="Staff Engineer")
        self.record()
        for name, mode in (("history.jsonl", 0o600), ("last-read", 0o700), ("last-read/linkedin.json", 0o600)):
            self.assertEqual(stat.S_IMODE((self.folder / name).stat().st_mode), mode, name)

    def test_a_misspelled_profile_is_reported(self):
        self.read()
        result = self.run_script("record", "--source", "linkdin")
        self.assertEqual(result.returncode, 2)
        self.assertIn("linkdin", result.stderr)


class ShowTest(FolderTest):
    def test_an_entry_shows_what_changed_and_who_changed_it(self):
        self.run_script("add", "--source", "linkedin", "--label", "LinkedIn", "--what", "Skills", "--date", "2026-01-15",
                        "--added", "Python", "--added", "GraphQL", "--removed", "Music", "--note", "3 endorsements lost")
        self.assertEqual(self.run_script("show").stdout, (
            "2026-01-15 · LinkedIn · Skills · changed by Claude, approved by you\n"
            "  Added:    Python, GraphQL\n"
            "  Removed:  Music\n"
            "  Note:     3 endorsements lost\n"))

    def test_a_change_made_elsewhere_says_so(self):
        self.read()
        self.record()
        self.read(headline="Staff Engineer")
        self.record()
        self.assertEqual(self.run_script("show").stdout, (
            "2026-01-15 · LinkedIn · Headline · changed outside resume-sync\n"
            "  Old:      Senior Full-Stack Engineer\n"
            "  New:      Staff Engineer\n"))

    def test_history_can_be_limited_to_a_profile_and_a_date(self):
        for source, day in (("linkedin", "2025-12-31"), ("linkedin", "2026-01-01"), ("website", "2026-01-02")):
            h.append(self.folder, [{"date": day, "source": source, "label": source, "by": "claude", "what": "Headline",
                                    "old": "a", "new": day}])
        shown = self.run_script("show", "--source", "linkedin", "--since", "2026-01-01").stdout
        self.assertEqual([day in shown for day in ("2025-12-31", "2026-01-01", "2026-01-02")], [False, True, False])

    def test_no_history_yet_is_not_an_error(self):
        result = self.run_script("show")
        self.assertEqual((result.returncode, result.stdout), (0, "No changes recorded.\n"))

    def test_a_damaged_line_is_reported_by_number(self):
        (self.folder / "history.jsonl").write_text('{"date": "2026-01-15"}\n{oops\n', encoding="utf-8")
        result = self.run_script("show")
        self.assertEqual(result.returncode, 2)
        self.assertIn("line 2", result.stderr)

    def test_an_entry_needs_something_that_changed(self):
        result = self.run_script("add", "--source", "linkedin", "--what", "Skills")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.folder / "history.jsonl").exists())

    def test_the_example_history_can_be_shown(self):
        examples = Path(__file__).parent.parent / "examples"
        result = subprocess.run([sys.executable, SCRIPTS / "history.py", "--folder", examples, "show"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("changed by Claude", result.stdout)


if __name__ == "__main__":
    unittest.main()
