import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "skills/resume-sync/scripts"
sys.path.insert(0, str(SCRIPTS))
import compare as c  # noqa: E402

RESUME = {
    "name": "Sam Rivera",
    "headline": "Senior Full-Stack Engineer | AWS Certified",
    "location": "Cebu City, Philippines",
    "email": "sam@example.com",
    "phone": "+63 900 000 0000",
    "yearsExperience": "10+",
    "links": {"github": "https://github.com/sam-example"},
    "jobs": [
        {"company": "Northwind Traders, Inc.", "title": "Cloud Engineer", "start": "2024-03", "end": "present"},
        {"company": "Northwind Traders, Inc.", "title": "Senior Software Engineer", "start": "2022-06", "end": "2024-02"},
        {"company": "Fabrikam", "title": "Software Engineer", "start": "2019-03", "end": "2022-05", "location": "Singapore"},
        {"company": "Puzzle League", "title": "Programmer", "start": "2015-10", "end": "2019-02"},
    ],
    "education": [{"school": "University of Cebu", "degree": "BS in Information Technology", "end": "2015"}],
    "certifications": [
        {"name": "AWS Certified Solutions Architect – Associate", "issuer": "Amazon Web Services", "date": "2025-01"},
        {"name": "Terraform: The Complete Guide", "issuer": "Udemy", "date": "2024-02"},
    ],
    "skills": ["React", "Node.js", "AWS", "Docker"],
}
TODAY = date(2026, 1, 15)


class CompareTest(unittest.TestCase):
    def report(self, settings=None, previous=None, **profiles):
        with tempfile.TemporaryDirectory() as folder:
            for name, facts in {"resume": RESUME, **profiles}.items():
                Path(folder, f"{name}.json").write_text(json.dumps(facts), encoding="utf-8")
            return c.compare(folder, settings, previous, TODAY)

    def found(self, *args, **kwargs):
        return {f["id"]: f for f in self.report(*args, **kwargs)["findings"]}

    def test_an_identical_profile_is_in_sync(self):
        report = self.report(site=copy.deepcopy(RESUME))
        self.assertEqual((report["findings"], report["verdict"]), ([], "In sync"))

    def test_what_a_profile_does_not_show_is_not_a_mismatch(self):
        self.assertEqual(self.found(github={"headline": "Senior Fullstack Engineer"}), {})

    def test_wording_that_means_the_same_is_not_a_mismatch(self):
        self.assertEqual(self.found(site={
            "headline": "Sr. Full Stack Engineer · Open to work",
            "location": "Cebu City, PH",
            "phone": "0900 000 0000",
            "yearsExperience": 10,
            "links": {"github": "http://www.github.com/sam-example/"},
            "jobs": [
                {"company": "Northwind Traders", "title": "Senior Software Engineer | Cloud Engineer", "start": "2022-06", "end": "present"},
                {"company": "Fabrikam Ltd", "title": "Software Engineer", "start": "2019", "end": "2022"},
                {"company": "Puzzleleague.org", "title": "Programmer", "start": "2015", "end": "2019"},
            ],
            "education": [{"school": "University of Cebu", "degree": "Bachelor of Science, Information Technology", "end": "2015"}],
            "certifications": [
                {"name": "AWS Certified Solutions Architect - Associate", "date": "2025"},
                {"name": "Terraform The Complete Guide from Beginner to Expert"},
            ],
            "skills": ["React.js", "Node", "Amazon Web Services (AWS)", "docker"],
        }), {})

    def test_wrong_contact_details_are_important(self):
        found = self.found(site={"email": "old@example.com", "phone": "+63 911 111 1111"})
        self.assertEqual({k: f["severity"] for k, f in found.items()}, {"site:email": "high", "site:phone": "high"})

    def test_job_dates(self):
        jobs = [
            {"company": "Northwind Traders", "start": "2022-06", "end": "2025-10"},
            {"company": "Fabrikam", "start": "2019-04", "end": "2022-05"},
            {"company": "Puzzle League", "start": "2015-03", "end": "2019-02"},
        ]
        found = self.found(site={"jobs": jobs})
        self.assertEqual({k: (f["resume"], f["profile"], f["severity"]) for k, f in found.items()}, {
            "site:job:northwind-traders-inc-2022:end": ("Present", "Oct 2025", "high"),
            "site:job:fabrikam-2019:start": ("Mar 2019", "Apr 2019", "medium"),
            "site:job:puzzle-league-2015:start": ("Oct 2015", "Mar 2015", "high"),
        })

    def test_two_separate_periods_at_one_company_stay_separate(self):
        resume = {"jobs": [
            {"company": "Contoso", "title": "Team Lead", "start": "2020-12", "end": "2022-04"},
            {"company": "Contoso", "title": "Engineer", "start": "2017-03", "end": "2019-02"},
        ]}
        years = {"jobs": [
            {"company": "Contoso", "title": "Team Lead", "start": "2020", "end": "2022"},
            {"company": "Contoso", "title": "Engineer", "start": "2017", "end": "2019"},
        ]}
        self.assertEqual(self.found(resume=resume, site=years), {})
        self.assertEqual(list(self.found(resume=resume, site={"jobs": years["jobs"][:1]})), ["site:job:contoso-2017"])

    def test_a_dropped_rank_is_a_mismatch_but_extra_detail_is_not(self):
        self.assertTrue(c.role_matches("AWS Cloud Engineer", ["Cloud Engineer"]))
        self.assertFalse(c.role_matches("Software Engineer", ["Senior Software Engineer"]))
        self.assertFalse(c.role_matches("Senior Full-Stack Developer", ["Senior Full-Stack Engineer"]))

    def test_missing_and_extra_entries(self):
        found = self.found(site={
            "jobs": RESUME["jobs"][:3] + [{"company": "Tailspin Toys", "title": "Advisor", "start": "2025-02", "end": "present"}],
            "certifications": [RESUME["certifications"][0], {"name": "Scrum Master", "date": "2025-11"}],
        })
        self.assertEqual({k: f["kind"] for k, f in found.items()}, {
            "site:job:puzzle-league-2015": "missing",
            "site:job:tailspin-toys-2025": "extra",
            "site:certification:terraform-the-complete-guide": "missing",
            "site:certifications:extra": "extra",
        })

    def test_different_levels_of_a_certificate_are_not_the_same(self):
        associate = "AWS Certified Solutions Architect – Associate"
        self.assertTrue(c.similar(associate, "AWS Certified Solutions Architect"))
        self.assertFalse(c.similar(associate, "AWS Certified Solutions Architect - Professional"))
        self.assertFalse(c.similar(associate, "AWS Certified Developer - Associate"))

    def test_a_partial_list_does_not_report_missing_entries(self):
        self.assertEqual(self.found(github={"certifications": RESUME["certifications"][:1], "partial": ["certifications"]}), {})

    def test_skills_are_one_minor_finding(self):
        report = self.report(site={"skills": ["React", "AWS", "Rust"]})
        self.assertEqual([(f["kind"], f["resume"], f["profile"]) for f in report["findings"]],
                         [("missing", "Node.js, Docker", "not listed"), ("extra", "not listed", "Rust")])
        self.assertEqual(report["verdict"], "Only minor differences")

    def test_profiles_that_outvote_the_resume_put_it_in_doubt(self):
        other = {"jobs": [{**RESUME["jobs"][2], "start": "2019-04"}], "partial": ["jobs"]}
        right = {"jobs": [RESUME["jobs"][2]], "partial": ["jobs"]}
        doubted = self.report(a=other, b=other)["findings"]
        self.assertTrue(all(f["checkResume"] for f in doubted))
        self.assertIn("Check which is right", doubted[0]["suggestion"])
        # Two against two, counting the resume itself.
        self.assertFalse(any(f["checkResume"] for f in self.report(a=other, b=other, c=right)["findings"]))
        self.assertFalse(any(f["checkResume"] for f in self.report(a=other)["findings"]))
        # Two parts of one website share a vote.
        self.assertFalse(any(f["checkResume"] for f in self.report(a=other, b={**other, "partOf": "a"})["findings"]))
        # A profile that only shows "2019" fits both answers, so it has no vote.
        vague = {"jobs": [{**RESUME["jobs"][2], "start": "2019", "end": "2022"}], "partial": ["jobs"]}
        self.assertTrue(all(f["checkResume"] for f in self.report(a=other, b=other, c=vague)["findings"]))

    def test_the_same_difference_in_two_places_is_one_issue(self):
        report = self.report(a={"email": "old@example.com"}, b={"email": "old@example.com"}, c={"email": "older@example.com"})
        self.assertEqual([f["number"] for f in report["findings"]], [1, 1, 2])
        text = c.markdown(report)
        self.assertIn("2 worth fixing in 3 places, 2 of them important", text)
        self.assertIn("| 1 | a, b | Email |", text)

    def test_accepted_differences_come_back_if_the_value_changes(self):
        settings = {"accepted": [{"match": "*:phone", "profile": "+66 1", "reason": "Local number"}]}
        report = self.report(settings, site={"phone": "+66 1"})
        self.assertEqual((report["findings"], report["accepted"][0]["reason"]), ([], "Local number"))
        self.assertEqual(list(self.found(settings, site={"phone": "+66 2"})), ["site:phone"])

    def test_profiles_that_were_not_read_are_listed_not_passed(self):
        settings = {"sources": [
            {"id": "linkedin", "label": "LinkedIn"},
            {"id": "indeed", "label": "Indeed", "enabled": False},
            {"id": "site", "label": "Website"},
        ]}
        report = self.report(settings, linkedin={"status": "signed_out"})
        self.assertEqual(report["checked"], [])
        self.assertEqual({n["label"]: n["why"] for n in report["notChecked"]},
                         {"LinkedIn": "not signed in", "Indeed": "switched off", "Website": "not read"})

    def test_changes_since_last_time(self):
        first = self.report(site={"email": "old@example.com"}, other={"email": "old@example.com"})
        second = self.report(previous=first, site={"email": "sam@example.com", "phone": "+63 911 111 1111"},
                             other={"status": "blocked"})
        self.assertEqual(second["fixed"], ["site: Email"])
        self.assertEqual(second["new"], [1])

    def test_many_mismatches(self):
        profile = {"email": "old@example.com", "headline": "Barista", "location": "Oslo, Norway", "yearsExperience": 3}
        self.assertEqual(self.report(site=profile)["verdict"], "A few mismatches")
        self.assertEqual(self.report({"manyMismatches": 4}, site=profile)["verdict"], "Many mismatches")

    def test_certificates_that_need_renewing(self):
        notes = self.report(site={"partial": ["certifications"], "certifications": [
            {"name": "English test", "expires": "2026-03"}, {"name": "Old badge", "expires": "2025-12"},
            {"name": "Cloud badge", "expires": "2028-01"}]})["certificates"]
        self.assertEqual(notes, ["English test expires in Mar 2026.", "Old badge expired in Dec 2025."])

    def test_years_of_experience_are_checked_against_today(self):
        # Sam's first job started in October 2015, so January 2026 makes ten full years.
        self.assertEqual(self.found(site={"yearsExperience": "10+"}), {})
        self.assertEqual(self.found(site={"yearsExperience": "15+"})["site:years"]["suggestion"], 'Change to "10+"')
        self.assertEqual(self.found(site={"yearsExperience": 8})["site:years"]["resume"], "10 years since Oct 2015")
        stale = self.report(resume={**RESUME, "yearsExperience": "8"}, site={"yearsExperience": "10"})["findings"]
        self.assertEqual([(f["id"], f["checkResume"]) for f in stale], [("resume:years", True)])

    def test_the_year_on_the_page_must_be_this_year(self):
        report = self.report(old={"pageYear": 2024}, new={"pageYear": "2026"})
        self.assertEqual([(f["id"], f["suggestion"]) for f in report["findings"]], [("old:page-year", 'Change to "2026"')])
        self.assertEqual([row["pageYear"] for row in report["upToDate"]],
                         [None, {"shown": "2026", "ok": True}, {"shown": "2024", "ok": False}])

    def test_a_profile_without_the_current_job_is_out_of_date(self):
        rows = self.report(a={"jobs": RESUME["jobs"]}, b={"jobs": RESUME["jobs"][1:]}, c={"headline": "Senior Full-Stack Engineer"})["upToDate"]
        self.assertEqual([row["currentJob"] and row["currentJob"]["ok"] for row in rows], [True, True, False, None])

    def test_future_dates_and_broken_links_are_important(self):
        found = self.found(site={"brokenLinks": ["https://old.example.com"], "partial": ["certifications"],
                                 "certifications": [{"name": "Cloud badge", "date": "2027-01"}]})
        self.assertEqual({k: f["severity"] for k, f in found.items() if k != "site:certifications:extra"},
                         {"site:future:cloud-badge": "high", "site:broken-link:old-example-com": "high"})

    def test_bad_input_is_explained(self):
        for facts, message in [({"jobs": [{"company": "Fabrikam", "start": "March 2019"}]}, "is not a date"),
                               ({"jobs": [{"title": "Engineer"}]}, "company"), ({"status": "maybe"}, "unknown status")]:
            with self.assertRaisesRegex(ValueError, message):
                self.report(site=facts)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            run = lambda *args: subprocess.run([sys.executable, SCRIPTS / "compare.py", folder, *args], capture_output=True, text=True)
            self.assertEqual(run().returncode, 2)
            Path(folder, "resume.json").write_text(json.dumps(RESUME))
            Path(folder, "site.json").write_text(json.dumps({"label": "My | site", "email": "old@example.com"}))
            out = Path(folder, "out")
            result = run("--json", out, "--today", "2026-01-15")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("| 1 | My \\| site | Email | sam@example.com | old@example.com |", result.stdout)
            self.assertEqual(json.loads(out.read_text())["date"], "2026-01-15")


if __name__ == "__main__":
    unittest.main()
