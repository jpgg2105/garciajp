# garciajp.com

Personal site of Juan Pablo García, served by GitHub Pages from the root of `main`.

## How it's put together

- `src/index.html` is the source of the whole site: styles, content and code in one file. All the text lives in the JSON block near the bottom (`<script type="application/json" id="content">`).
- `build.py` turns it into the published site in the repo root. For every address (`/projects/research-agent/`, `/resume/` and so on) it:
  - writes a page with its own title, description, link preview and structured data,
  - pre-renders it in a headless browser, so Google, link previews and AI crawlers see the full text without running JavaScript.
  The shared styles, content and code are written once to `assets/` (site.css, content.js, site.js), so each page stays small and its text comes first.
  It also renders the link-preview image `og.png` from `src/og.html` and writes `404.html`, `sitemap.xml` and `robots.txt`.
- Everything in the root except `build.py`, `README.md`, `resume.pdf` and `CNAME` is generated. Edit `src/`, never the generated pages.

## The look

The site uses the identity of the channel, in its BlueOrange set: navy ground, cool white ink, orange accent, and no fourth colour. IM Fell for everything, Courier Prime for code. The fonts are in `assets/fonts/`.

- The bell, the paper and the favicons come from `src/brand/brand.py`, through `src/brand/export.py`.
- The drawing of each project, article and page is one line in `src/brand/topics.py`, which uses the drawing engine of the YouTube channel. Run it only when a drawing changes.
- Each project has a `word` and an `art` (the drawing) in the JSON; each post has an `art`.
- The texts of the home page, in English and Spanish, are in `HOME` near the top of the script.
- Every page has a Spanish version under `/es/`. The texts are written once, in English, and `src/es.json` holds the Spanish for each one (keys that start with `~` are labels inside the drawings). A text without a translation shows in English.
- `/stack/` and `/services/` forward to `/about/`, where that content lives now.

## Updating the site

```
pip install playwright                    # once
python -m playwright install chromium     # once

# edit the JSON in src/index.html, then:
python build.py
git add -A
git commit -m "Update site"
git push
```

GitHub Pages publishes it in about a minute. Preview first with `python -m http.server 8000` and open http://localhost:8000.

## Editing the content

| Field | What it does |
| --- | --- |
| `booked` | Months that are full, as `"YYYY-MM"`. The About page shows the next three months as Booked or Available. |
| `calUser` | Your cal.com username. Empty: "Book a call" opens an email with the meeting and day filled in. |
| `links.x` | Your X profile URL. Empty hides the icon. |
| `person` | Facts used in the structured data Google reads (job title, city, schools, topics). |
| `projects` | One entry per project page. `slug` becomes the address. `flows` are the architecture diagrams: each step is `["Name", "detail"]`. `code` and `demo` are optional links; when `code` is empty, `codeNote` is shown instead. A project spread over several repositories lists them in `repos` as `["label", "url"]`, one button each. |
| `posts` | Blog entries. `kind` is `"article"`, `"interview"` or `"note"`. `body` is a list of paragraphs; in interviews, a question is `{"q": "..."}`. |
| `shipped` | Stack items marked as used in client work. |

A post looks like this:

```json
{ "slug": "hybrid-retrieval", "kind": "article", "date": "2026-10-20", "read": 6,
  "title": "Why I use hybrid retrieval", "excerpt": "One line that appears in the list and in search results.",
  "body": ["First paragraph.", "Second paragraph."] }
```

## Live demos

GitHub Pages only serves static files, so a demo that runs Python or a model is hosted elsewhere (Hugging Face Spaces, Streamlit Community Cloud, Render, Fly.io) and linked from the project's `demo` field. For an address like `demo.garciajp.com`, add a CNAME record for `demo` at your DNS provider pointing to that host, and set the custom domain on the host's side.
