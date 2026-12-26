# Facts files

One JSON file per profile in `~/.config/resume-sync/facts/`, named after the source's `id`, plus `resume.json`. All of them use the same fields:

```json
{
  "label": "LinkedIn",
  "status": "read",
  "readAt": "2026-01-15",
  "name": "Sam Rivera",
  "headline": "Senior Full-Stack Engineer | AWS Certified",
  "location": "Cebu City, Philippines",
  "email": "sam@example.com",
  "phone": "+63 900 000 0000",
  "yearsExperience": "10+",
  "pageYear": 2026,
  "links": { "website": "https://example.com", "github": "https://github.com/sam-example" },
  "jobs": [
    { "company": "Northwind Traders", "title": "Cloud Engineer", "start": "2024-03", "end": "present", "location": "Singapore" }
  ],
  "education": [
    { "school": "University of Cebu", "degree": "BS in Information Technology", "start": "2011", "end": "2015" }
  ],
  "certifications": [
    { "name": "AWS Certified Solutions Architect – Associate", "issuer": "Amazon Web Services", "date": "2025-01", "expires": "2028-01" }
  ],
  "skills": ["React", "Node.js", "AWS"],
  "partial": ["certifications"],
  "brokenLinks": ["https://old.example.com"]
}
```

## Conventions

- **Leave out what the page doesn't show.** A missing field means "this page doesn't cover that", and it isn't compared. An empty list means "this page has the section and it is empty", so everything on the resume counts as missing from it.
- **`partial`** names sections that only show a selection, such as "Top skills" or a README that lists its favourite certifications. Entries are still compared, but missing ones aren't reported. Use it too if you couldn't load a whole list.
- **Dates** are `"2024-06"`, or `"2024"` if only the year is shown, or `"present"`. Don't invent a month: `"2024"` is compared by year only.
- **Jobs:** one entry per role, copied as shown. Don't merge or split roles to match the resume, because the script does that. For freelance work, use the name the page uses.
- **`yearsExperience`:** copy the claim, including the "+". The script checks it against today's date and the first job on the resume. If the career started before that job, set `careerStart` in the settings.
- **`pageYear`:** the year the page gives for itself, such as "© 2026" or "Updated 2026", or the year in the resume's title or file name. For a range, use the last year. Ignore the footer of a site the user doesn't own, such as LinkedIn's.
- **`brokenLinks`:** links on the page that no longer open.
- **`partOf`:** the `id` of the main page, for a second facts file about the same site. It keeps one site from counting as two opinions.
- **Headline:** the full line. The script compares the first role in it.
- **Certifications:** put language tests such as IELTS here, even if the resume lists them under languages.
- **Skills:** a flat list with one skill per entry, so `"Node.js (Express, NestJS)"` becomes three.
- **`status`:** `read`, `not_found`, `signed_out`, `blocked` or `off`. Anything other than `read` needs no other fields.
