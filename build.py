"""Build garciajp.com.

src/index.html is the only file you edit. This script:

  1. copies it to every address (projects/<slug>/, resume/, writing/<slug>/ ...)
     with the right title, description, link preview and structured data,
  2. pre-renders each page in a headless browser, so search engines, link
     previews and AI crawlers see the full text without running JavaScript,
  3. renders the link-preview image og.png from src/og.html, plus one per
     explainer (writing/<slug>/og.png) showing a frame of its animation,
  4. writes 404.html, sitemap.xml, robots.txt, feed.xml (RSS) and llms.txt.

The finished pages land in the repo root, which is what GitHub Pages serves.
After editing src/index.html:

    pip install playwright && python -m playwright install chromium   # once
    python build.py
    git add -A && git commit -m "Update site" && git push

Preview with `python -m http.server 8000` and open http://localhost:8000.
`python build.py --no-prerender` skips the browser steps if Playwright isn't installed.
"""
import functools
import html
import json
import re
import sys
import threading
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
OUT = ROOT
MANIFEST = ROOT / ".routes"

src = (SRC / "index.html").read_text(encoding="utf-8")
match = re.search(r'<script type="application/json" id="content">(.*?)</script>', src, re.S)
if not match:
    raise SystemExit("Could not find the content block in index.html")
try:
    site = json.loads(match.group(1))
except json.JSONDecodeError as err:
    raise SystemExit(f"The content block in index.html is not valid JSON: {err}")

name = site["name"]
domain = site["domain"].rstrip("/")
default_desc = site["description"]
info = site.get("person", {})
home_title = f"{name} · AI Developer in Argentina, RAG and Agents"

# Shared styles, content and code go to /assets so every page is small and its text comes first.
import hashlib
ASSETS = OUT / "assets"
ASSETS.mkdir(exist_ok=True)
def _asset(name, text):
    (ASSETS / name).write_text(text, encoding="utf-8")
    return f"/assets/{name}?v={hashlib.sha1(text.encode()).hexdigest()[:10]}"
_style = re.search(r"<style>(.*?)</style>", src, re.S)
_content = re.search(r'<script type="application/json" id="content">(.*?)</script>', src, re.S)
_main = list(re.finditer(r"<script>(.*?)</script>", src, re.S))[-1]
css_url = _asset("site.css", _style.group(1).strip() + "\n")
data_url = _asset("content.js", "window.__CONTENT__ = " + json.dumps(site, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n")
es = json.loads((SRC / "es.json").read_text(encoding="utf-8"))
es_url = _asset("es.js", "window.__ES__ = " + json.dumps(es, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n")
js_url = _asset("site.js", _main.group(1).strip() + "\n")
template = (src[:_style.start()] + f'<link rel="stylesheet" href="{css_url}">'
            + src[_style.end():_content.start()] + f'<script src="{data_url}"></script>'
            + src[_content.end():_main.start()] + f'<script src="{js_url}"></script>' + src[_main.end():])

person = {
    "@type": "Person",
    "@id": f"{domain}/#person",
    "name": name,
    "url": f"{domain}/",
    "image": f"{domain}/og.png",
    "jobTitle": info.get("jobTitle"),
    "description": default_desc,
    "email": f"mailto:{site['email']}",
    "address": {"@type": "PostalAddress", "addressLocality": info.get("locality"),
                "addressRegion": info.get("region"), "addressCountry": info.get("country")},
    "alumniOf": [{"@type": "CollegeOrUniversity", "name": n} for n in info.get("alumniOf", [])],
    "worksFor": {"@type": "Organization", "name": info["worksFor"]} if info.get("worksFor") else None,
    "knowsAbout": info.get("knowsAbout", []),
    "knowsLanguage": info.get("knowsLanguage"),
    "sameAs": [u for u in site["links"].values() if u],
}
person = {k: v for k, v in person.items() if v}
author = {"@id": f"{domain}/#person"}

# Addresses whose content moved: they forward to the new place, so old links keep working.
moved = {"/stack/": "/about/#stack", "/services/": "/about/#how-i-work"}
moved.update({"/es" + k: "/es" + v for k, v in list(moved.items())})

# path -> (title, description, structured data)
pages = {
    "/": (home_title, default_desc, [
        {"@type": "ProfilePage", "url": f"{domain}/", "name": home_title, "mainEntity": person},
        {"@type": "WebSite", "url": f"{domain}/", "name": name, "author": author},
    ]),
    "/projects/": (f"Projects · {name}", "AI projects by Juan Pablo García: RAG pipelines, agents, evaluation and the products around them.", [
        {"@type": "CollectionPage", "url": f"{domain}/projects/", "name": "Projects", "author": person,
         "hasPart": [{"@type": "CreativeWork", "name": p["title"], "url": f"{domain}/projects/{p['slug']}/"} for p in site["projects"]]},
    ]),
    "/resume/": (f"Resume · {name}", site["resume"]["summary"], [
        {"@type": "ProfilePage", "url": f"{domain}/resume/", "name": "Resume", "mainEntity": person},
    ]),
    "/about/": (f"About · {name}", "Why I work with AI, how I build it and check that it works, the tools I use, and what it's like to work with me.", [
        {"@type": "AboutPage", "url": f"{domain}/about/", "name": "About", "mainEntity": person},
    ]),
    "/writing/": (f"Writing · {name}", "Articles, interviews and notes on building with AI.", [
        {"@type": "Blog", "url": f"{domain}/writing/", "name": f"{name} · Writing", "author": person},
    ]),
    "/book/": (f"Let's talk · {name}", "Schedule a 15-minute intro call, a longer conversation or a technical deep dive.", [
        {"@type": "ContactPage", "url": f"{domain}/book/", "name": "Book a call", "about": person},
    ]),
}
for p in site["projects"]:
    work = {"@type": "CreativeWork", "url": f"{domain}/projects/{p['slug']}/", "name": p["title"],
            "description": p["summary"], "author": person, "keywords": ", ".join(p["stack"])}
    if p.get("code"):
        work["codeRepository"] = p["code"]
        work["@type"] = "SoftwareSourceCode"
    pages[f"/projects/{p['slug']}/"] = (f"{p['title']} · {name}", p["summary"], [work])
for p in site.get("posts", []):
    pages[f"/writing/{p['slug']}/"] = (f"{p['title']} · {name}", p.get("excerpt", default_desc), [
        {"@type": "BlogPosting", "url": f"{domain}/writing/{p['slug']}/", "headline": p["title"],
         "description": p.get("excerpt", ""), "datePublished": p["date"], "author": person,
         "genre": site["labels"].get(p["kind"], p["kind"]),
         **({"isBasedOn": p["source"]["url"]} if p.get("source") else {}),
         **({"citation": [{"@type": "CreativeWork", "name": t, **({"url": u} if u else {})} for t, u in p["refs"]]} if p.get("refs") else {})},
    ])

# every page again in Spanish, under /es/
TABS_ES = {"/projects/": "Proyectos", "/resume/": "CV", "/about/": "Sobre mí", "/writing/": "Artículos", "/book/": "Contacto"}
DESC_ES = {"/": "Juan Pablo García, desarrollador de IA en Argentina. Construyo sistemas de RAG y agentes, y mido si funcionan.",
           "/projects/": "Proyectos de IA de Juan Pablo García, con RAG, agentes, evaluación y los productos alrededor.",
           "/about/": "Cómo hago sistemas de IA, cómo compruebo que funcionan, qué herramientas uso y cómo es trabajar conmigo.",
           "/writing/": "Explicaciones animadas y artículos sobre cómo construir con IA.", "/book/": "Agendá una primera llamada de 15 minutos, una charla más larga o una charla técnica."}
def _es(o):
    return es.get(o, o) if isinstance(o, str) else [_es(x) for x in o] if isinstance(o, list) else {k: (v if k in ("url", "@id", "@type", "sameAs") else _es(v)) for k, v in o.items()} if isinstance(o, dict) else o
for path, (title, desc, ld) in list(pages.items()):
    t = title.rsplit(" · ", 1)[0]
    title_es = f"{name} · Desarrollador de IA en Argentina, RAG y agentes" if path == "/" else f"{TABS_ES.get(path) or es.get(t, t)} · {name}"
    ld_es = json.loads(json.dumps(_es(ld)).replace(f'"{domain}{path}"', f'"{domain}/es{path}"'))
    for x in ld_es:
        x["inLanguage"] = "es"
    pages["/es" + path] = (title_es, DESC_ES.get(path) or es.get(desc, desc), ld_es)

explainers = [p for p in site.get("posts", []) if p.get("kind") == "explainer" and p.get("scene")]
og_images = {f"/writing/{p['slug']}/": (f"{domain}/writing/{p['slug']}/og.png", f"{p['title']}, an animated explainer by {name}")
             for p in explainers}
og_images.update({"/es" + k: v for k, v in list(og_images.items())})


def head_for(path, title, desc, ld, noindex=False):
    t, d = html.escape(title), html.escape(desc, quote=True)
    u = html.escape(domain + path, quote=True)
    img = og_images.get(path)
    out = re.sub(r"<title>.*?</title>", f"<title>{t}</title>", template, count=1, flags=re.S)
    out = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{d}">', out, count=1)
    out = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{u}">', out, count=1)
    out = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{u}">', out, count=1)
    out = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{t}">', out, count=1)
    out = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{d}">', out, count=1)
    if img:
        out = out.replace(f'content="{domain}/og.png"', f'content="{html.escape(img[0], quote=True)}"')
        out = re.sub(r'<meta property="og:image:alt" content="[^"]*">', f'<meta property="og:image:alt" content="{html.escape(img[1], quote=True)}">', out, count=1)
        out = out.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">', 1)
    graph = json.dumps({"@context": "https://schema.org", "@graph": ld}, ensure_ascii=False).replace("</", "<\\/")
    out = out.replace('<script type="application/ld+json" id="ld">{}</script>',
                      f'<script type="application/ld+json" id="ld">{graph}</script>', 1)
    if "/writing/" in path and not path.endswith("/writing/"):
        out = out.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">', 1)
    if path in pages:
        en = path[3:] if path.startswith("/es/") else path
        out = out.replace("</title>", f'</title>\n<link rel="alternate" hreflang="en" href="{domain}{en}">\n<link rel="alternate" hreflang="es" href="{domain}/es{en}">', 1)
    if path.startswith("/es/"):
        out = out.replace('<html lang="en">', '<html lang="es">', 1).replace(f'<script src="{data_url}">', f'<script src="{es_url}"></script><script src="{data_url}">', 1)
    if noindex:
        out = out.replace('<meta name="color-scheme"', '<meta name="robots" content="noindex">\n<meta name="color-scheme"', 1)
    return out


def target(path):
    return OUT / "index.html" if path == "/" else OUT / path.strip("/") / "index.html"


# 1. write every page, and remove pages from an earlier build whose route is gone
old = set(MANIFEST.read_text(encoding="utf-8").split()) if MANIFEST.exists() else set()
for path in old - set(pages):
    f = target(path)
    if path != "/" and f.exists():
        f.unlink()
        try:
            f.parent.rmdir()
        except OSError:
            pass
        print(f"removed {path}")
MANIFEST.write_text("\n".join(sorted(pages)) + "\n", encoding="utf-8")
for path, (title, desc, ld) in pages.items():
    f = target(path)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(head_for(path, title, desc, ld), encoding="utf-8")
for path, to in moved.items():
    f = target(path)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(name)}</title>'
                 f'<link rel="canonical" href="{domain}{to.split("#")[0]}"><meta http-equiv="refresh" content="0;url={to}">'
                 f'<style>html{{background:#122C4E;color:#EEF4FA}}</style></head><body><a href="{to}" style="color:inherit">This page moved</a></body></html>\n', encoding="utf-8")
(OUT / "404.html").write_text(head_for("/404.html", f"Not found · {name}", default_desc, [], noindex=True), encoding="utf-8")
(OUT / ".nojekyll").write_text("", encoding="utf-8")
today = date.today().isoformat()
# A post's lastmod is its own date, so Google can trust the field; other pages use the build date.
post_dates = {f"/writing/{p['slug']}/": p.get("updated") or p.get("date") for p in site.get("posts", [])}
post_dates.update({"/es" + k: v for k, v in list(post_dates.items())})
(OUT / "sitemap.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(f"  <url><loc>{domain}{u}</loc><lastmod>{post_dates.get(u) or today}</lastmod></url>\n" for u in pages)
    + "</urlset>\n", encoding="utf-8")
(OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {domain}/sitemap.xml\n", encoding="utf-8")

# RSS feed of the writing, newest first
from email.utils import format_datetime
from datetime import datetime, timezone
posts_sorted = sorted(site.get("posts", []), key=lambda p: p["date"], reverse=True)
def _rfc822(d):
    return format_datetime(datetime.fromisoformat(d).replace(hour=12, tzinfo=timezone.utc))
x = html.escape
(OUT / "feed.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
    f"  <title>{x(name)} · Writing</title>\n  <link>{domain}/writing/</link>\n"
    f'  <atom:link href="{domain}/feed.xml" rel="self" type="application/rss+xml"/>\n'
    "  <description>Animated explainers and notes on building with AI: RAG, agents, evaluation, alignment and problem solving.</description>\n"
    "  <language>en</language>\n"
    + (f"  <lastBuildDate>{_rfc822(posts_sorted[0]['date'])}</lastBuildDate>\n" if posts_sorted else "")
    + "".join(
        f"  <item>\n    <title>{x(p['title'])}</title>\n    <link>{domain}/writing/{p['slug']}/</link>\n"
        f"    <guid isPermaLink=\"true\">{domain}/writing/{p['slug']}/</guid>\n    <pubDate>{_rfc822(p['date'])}</pubDate>\n"
        f"    <description>{x(p.get('excerpt', ''))}</description>\n  </item>\n" for p in posts_sorted)
    + "</channel>\n</rss>\n", encoding="utf-8")

# llms.txt: a plain-text map of the site for AI assistants and answer engines (llmstxt.org)
def _line(title, path, note):
    return f"- [{title}]({domain}{path}): {note}"
llms = [f"# {name}", "", f"> {site['resume']['summary']}", "",
        f"Contact: {site['email']} · Book a call: {domain}/book/ · Resume (PDF): {domain}/{site['resumePdf'].split('?')[0]}",
        "Profiles: " + " · ".join(u for u in site["links"].values() if u), "",
        "## Main pages",
        _line("Projects", "/projects/", "client work and personal projects, each with the problem, the system and the result"),
        _line("About", "/about/", "why AI, how I build and measure, the stack, what I can do for you, and how a project runs"),
        _line("Resume", "/resume/", "experience, education and skills"),
        _line("Inicio en español", "/es/", "the home page in Spanish"),
        "", "## Projects"]
llms += [_line(p["title"], f"/projects/{p['slug']}/", p["summary"]) for p in site["projects"]]
llms += ["", "## Explainers (animated, step by step, with references)"]
llms += [_line(p["title"], f"/writing/{p['slug']}/", p.get("excerpt", "")) for p in posts_sorted if p.get("kind") == "explainer" and not p.get("notes")]
arts = [p for p in posts_sorted if p.get("kind") == "article" and not p.get("notes")]
if arts:
    llms += ["", "## Articles (measured results)"] + [_line(p["title"], f"/writing/{p['slug']}/", p.get("excerpt", "")) for p in arts]
other = [p for p in posts_sorted if p.get("notes") or p.get("kind") not in ("explainer", "article")]
if other:
    llms += ["", "## Other notes"] + [_line(p["title"], f"/writing/{p['slug']}/", p.get("excerpt", "")) for p in other]
(OUT / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf-8")


# 2. pre-render: run each page in a headless browser and keep the HTML it produces
OG_CARD = """async ([scene, S, title, n]) => {
  document.body.innerHTML = '';
  document.body.style.cssText = 'margin:0;overflow:hidden;background:#122C4E';
  const esc = s => s.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'})[c]);
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;inset:0;width:1200px;height:630px;box-sizing:border-box;padding:56px 0 56px 68px;display:grid;grid-template-columns:500px 1fr;gap:28px;color:#EEF4FA';
  c.innerHTML = `
    <div style="display:flex;flex-direction:column;justify-content:space-between;min-width:0">
      <div style="font:34px/1.2 var(--f-word)">Explainer <i style="color:#FF7A30;margin-left:.2em">${n} steps</i></div>
      <h1 style="font:${title.length > 48 ? 58 : title.length > 30 ? 68 : 80}px/1.04 var(--f-word)">${titled(title)}</h1>
      <div style="font:italic 28px var(--f-body);color:#A3B1C2">garciajp.com</div>
    </div>
    <canvas id="ogc" style="display:block;width:584px;height:518px"></canvas>`;
  document.body.appendChild(c);
  await document.fonts.load('20px "Courier Prime"'); await document.fonts.load('700 20px "Courier Prime"');
  exDraw(document.getElementById('ogc'), scene, S, 1.7, exColors());
}"""


def prerender():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed, so pages were not pre-rendered.\n"
              "  pip install playwright && python -m playwright install chromium")
        return False
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(OUT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    grab = """() => ({
        view: document.getElementById('view').innerHTML,
        nav: document.getElementById('nav').innerHTML,
        foot: document.querySelector('footer').innerHTML })"""
    jobs = [(p, target(p)) for p in pages] + [("/404.html", OUT / "404.html")]
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.add_init_script("window.__PRERENDER__ = true")   # keep the plain images: the page draws them when it opens
            for path, f in jobs:
                page.goto(base + path, wait_until="load")
                page.wait_for_selector("#view .page", timeout=15000)
                got = page.evaluate(grab)
                doc = f.read_text(encoding="utf-8")
                doc = doc.replace('<nav class="nav" id="nav" aria-label="Main"></nav>',
                                  f'<nav class="nav" id="nav" aria-label="Main">{got["nav"]}</nav>', 1)
                doc = doc.replace('<main class="wrap" id="view" tabindex="-1"></main>',
                                  f'<main class="wrap" id="view" tabindex="-1">{got["view"]}</main>', 1)
                doc = re.sub(r"<footer>.*?</footer>", lambda m: f'<footer>{got["foot"]}</footer>', doc, count=1, flags=re.S)
                f.write_text(doc, encoding="utf-8")
            # link-preview image, rendered from og.html with the site's fonts
            if (SRC / "og.html").exists():
                card = browser.new_page(viewport={"width": 1200, "height": 630})
                card.goto(base + "/src/og.html", wait_until="networkidle")
                card.evaluate("document.fonts.ready")
                card.screenshot(path=str(OUT / "og.png"))
            # one link-preview image per explainer: its title and a frame of its animation
            if explainers:
                card = browser.new_page(viewport={"width": 1200, "height": 630})
                card.goto(base + "/writing/", wait_until="networkidle")
                card.evaluate("document.fonts.ready")
                for p in explainers:
                    n = len(p["steps"])
                    S = p.get("ogFrame", min(n - .1, 2.85))
                    card.evaluate(OG_CARD, [p["scene"], S, p["title"], n])
                    card.wait_for_timeout(120)
                    card.screenshot(path=str(OUT / "writing" / p["slug"] / "og.png"))
            browser.close()
    finally:
        server.shutdown()
    return True


done = "--no-prerender" not in sys.argv and prerender()
print(f"Built {len(pages)} pages" + (", pre-rendered" if done else ", not pre-rendered"))
