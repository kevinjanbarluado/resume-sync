# resume-sync

**A Claude skill that keeps your resume and your online profiles telling the same story.**

You update LinkedIn, forget your website, and a year later the dates no longer match. Recruiters notice. This skill compares everything for you, shows what's different, suggests a fix for each one, and changes nothing until you say yes.

![Terminal demo: choosing which profiles to check, reading the list of mismatches, and approving two fixes](docs/demo.gif)

<sub>The demo uses a made-up person. The report in it is real output from the sample data in <a href="examples">examples</a>; Claude's own wording will vary.</sub>

## What it checks

| Profile | How it's read |
| --- | --- |
| GitHub profile | Public page |
| GitHub landing page (`username.github.io`) | Public page |
| Personal website | Public page, including the hidden details that search engines read |
| LinkedIn, Indeed, OnlineJobs.ph | Your own Chrome, where you're already signed in |
| Anything else, such as JobStreet or Upwork | Add its link |

You switch each profile on or off at the start of a check. If you don't have a profile on a site, it's skipped, and the report says so.

## What it finds

- **Differences:** job dates, titles, contact details, education, certifications and skills.
- **Signs of age:** last year's date on the page, the wrong years of experience, a missing current job, links that no longer open, and certificates about to expire.
- **Mistakes in the resume itself:** if several profiles agree with each other but not with your resume, it asks you which one is right.

It ignores differences that only look like mismatches, such as "Sr." and "Senior", "React.js" and "React", or two roles at one company listed as one.

## What it remembers

Every check adds to a history of what changed on each profile, when, and whether Claude did it or it happened somewhere else:

```
2025-12-02 · LinkedIn · Skills · changed by Claude, approved by you
  Added:    TypeScript, Terraform
  Removed:  Microsoft Office
  Note:     Removing a skill also removes its endorsements

2026-01-08 · Personal website · Headline · changed outside resume-sync
  Old:      Full-Stack Developer
  New:      Senior Full-Stack Engineer
```

Each report starts with what changed since the last one, and you can ask about it at any time.

## Install

You need [Claude Code](https://code.claude.com) and Python 3.10 or newer. For LinkedIn and the job sites, you also need the [Claude in Chrome](https://claude.com/chrome) extension.

In Claude Code, run:

```
/plugin marketplace add kevinjanbarluado/resume-sync
/plugin install resume-sync@resume-sync
```

## Use

Ask in your own words:

> Check my resume against my online profiles

> I started a new job in March. Which profiles need updating?

> Is my LinkedIn out of date?

> What changed on my LinkedIn this month?

The first time, it asks where your resume is and collects your profile links. After that, it also tells you what's new and what's been fixed since the last check.

## Your privacy

- Your resume details, settings, reports and history are saved only on your computer, in `~/.config/resume-sync/`. As with anything you ask Claude to read, Claude processes the text to do the work.
- It never signs in for you, types passwords or solves CAPTCHAs. If a site asks for one, it skips that site and tells you.
- It only opens your own profiles.
- Before every fix, it shows you the old and new text. Changes to your own sites come as a pull request.

## Try it without Claude

The comparison and the history are plain Python scripts with nothing to install:

```bash
git clone https://github.com/kevinjanbarluado/resume-sync
cd resume-sync
python3 skills/resume-sync/scripts/compare.py examples/facts --settings examples/settings.json
python3 skills/resume-sync/scripts/history.py --folder examples show
```

## Good to know

- Reading has been tested on GitHub, personal websites and LinkedIn. The Indeed and OnlineJobs.ph steps are written but not yet tested on the live sites.
- Websites change their layout. If a page can't be read, the report lists it as not checked instead of calling it a match.

## Development

```bash
python3 -m unittest discover -s tests   # run the tests
python3 docs/make-demo.py               # redraw the demo (needs Pillow)
```

| Path | What it is |
| --- | --- |
| `skills/resume-sync/SKILL.md` | The steps Claude follows |
| `skills/resume-sync/references/` | How to read each site, and the data format |
| `skills/resume-sync/scripts/compare.py` | The comparison |
| `skills/resume-sync/scripts/history.py` | The history of changes |
| `examples/` | Sample data for a made-up person |

## License

[MIT](LICENSE)
