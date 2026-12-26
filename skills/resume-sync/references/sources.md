# How to read and edit each profile

- [Any website](#any-website)
- [GitHub profile](#github-profile)
- [GitHub landing page and personal website](#github-landing-page-and-personal-website)
- [LinkedIn](#linkedin)
- [Indeed](#indeed)
- [OnlineJobs.ph](#onlinejobsph)
- [Other profiles](#other-profiles)

Sites change their layout often. If a page doesn't look as described here, go by what it shows.

## Any website

- **Long lists load in pieces.** Scroll to the end of the list and wait until nothing more appears before you write it down. Otherwise entries that haven't loaded yet look like they're missing. If you can't reach the end, name the section in `partial`.
- **Check links** on pages the user controls. A link is broken if the domain doesn't exist or the page returns 404 or 410. A 403 or 429 usually means the site refuses scripts, so open it in the browser before you call it broken.
- **Work at a normal pace,** one page at a time. If the site shows a verification screen, stop there.

## GitHub profile

**Read:** `gh api users/USERNAME` for the name, bio, company, location and website, and `gh api repos/USERNAME/USERNAME/readme` for the profile README. Both are public, so the web page works too. Compare the bio and the README with each other as well, because people often update only one.

A README usually shows years without months, and a selection of certifications. Copy the years as they are and set `partial`.

**Fix:** change the README in the `USERNAME/USERNAME` repository with a pull request. The bio, company and location are in the profile settings (`gh api -X PATCH user`, if the token allows it, or the browser).

## GitHub landing page and personal website

**Read:** the visible page first. Then read the part visitors don't see but search engines and link previews use, because it's easily forgotten when the page is updated:

- the title, description and `canonical` address
- `og:` and `twitter:` tags
- `<script type="application/ld+json">` blocks, which can hold a whole second resume

If these differ from the visible page, write them to their own file, such as `facts/website-search.json`, with `"partOf": "website"` and a label like "Personal website (search data)".

**Fix:** find where the text comes from before you edit. Many sites build the page from a data file, sometimes in another repository. Make the change there, open a pull request, and tell the user if the site also needs a separate deploy.

## LinkedIn

**Read:** these pages, where `NAME` is the last part of the profile address. The main page shortens each section, so use the detail pages for lists.

| Page | What it has |
| --- | --- |
| `/in/NAME/` | Headline, location, About |
| `/in/NAME/overlay/contact-info/` | Email, phone, website |
| `/in/NAME/details/experience/` | Jobs. Several roles at one company are grouped under its name |
| `/in/NAME/details/education/` | Education |
| `/in/NAME/details/certifications/` | Certifications. Loads about ten at a time |
| `/in/NAME/details/skills/` | Skills. Loads about ten at a time |

The contact page may also show a birthday and home address. The comparison doesn't need them, so don't write them down.

**Fix:** use the pencil next to the entry, or the plus button for a new one. Before saving:

- Turn off "Notify network", unless the user wants to announce the change.
- When you add a current job, check whether the form also offers to change the headline or end another job, and leave those as they are.

The email on the contact page is one of the account's own addresses, so changing it means changing account settings and confirming by email. Leave that to the user. Certifications synced from a connected app can't be edited on LinkedIn.

## Indeed

**Read:** open `https://profile.indeed.com/` in the browser. It leads to the user's own profile and resume if they have one. An uploaded resume file and the profile form are separate, so note which one you read. If the page only offers to create a profile, the status is `not_found`.

**Fix:** use the edit control on the section. For an uploaded file, tell the user which file to replace it with. Don't change visibility or job alert settings.

## OnlineJobs.ph

**Read:** sign-in is needed. Open `https://www.onlinejobs.ph/` in the browser and go to the user's own jobseeker profile from the account menu. Compare the title, experience, education and skills. If the account has no jobseeker profile, the status is `not_found`.

**Fix:** use the profile's edit page. Salary, availability and ID verification aren't on a resume, so leave them alone.

## Other profiles

JobStreet, Upwork, Wellfound, Glassdoor, Credly and similar sites work the same way: open the user's own profile, copy what it shows, and use its edit form for approved changes. Add each one to `sources` in the settings with an `id`, a `label` and its address, so it gets a switch too.
