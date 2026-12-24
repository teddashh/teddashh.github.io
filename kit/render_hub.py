#!/usr/bin/env python3
"""Render the project hub at https://teddashh.github.io/ from hub.json.

Usage:
    python3 kit/render_hub.py [repo-root]           # reads <repo-root>/hub.json, writes site/
    python3 kit/render_hub.py [repo-root] --check   # validate only
    python3 kit/render_hub.py --site-owner ted-h-com  # organization root

Deployment origin is independent of personal identity and project ownership.
Each host gets its own canonical URL, sitemap and cross-owner redirect stubs.

Shares the look, language switch, and validation rules of the project-page
kit (render.py). An optional "flows" list uses the same schema as a project
page: the same checks, the same --fd-* mapping, and flow.js plus flow.css
only when that list is present. A hub without flows renders the same files
as before. Standard library only.

A project whose repository moved to another account sets "repo" (owner/name):
its card links to that account's Pages site, and site/<slug>/ keeps a stand-in
that forwards the old address. "moved" does the same for a page that is not in
the directory. Without either, the output does not change.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
sys.path.insert(0, str(KIT))

import experience
import case_pages as C
import render as R  # noqa: E402

SITE_ROOT = R.SITE_ROOT
HUB_URL = f"{SITE_ROOT}/"
CSP = ("default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
       "connect-src 'none'; base-uri 'none'; form-action 'none'")


def validate(hub: dict) -> list[str]:
    """Validates hub.json against kit formatting and structure rules."""
    problems: list[str] = []
    for path, text in R.walk_strings(hub):
        for char, name in R.BANNED_DASHES.items():
            if char in text:
                problems.append(f"{path}: contains an {name} ({char!r})")
        lowered = text.lower()
        for term in R.PRIVATE_TERMS:
            if term in lowered:
                problems.append(f"{path}: mentions a private or employer term {term!r}")
        if path.endswith(".zh"):
            bad = sorted({c for c in text if c in R.SIMPLIFIED_ONLY})
            if bad:
                problems.append(f"{path}: Simplified-only characters {''.join(bad)!r}")
    for path, node in R.walk_bilingual(hub):
        if not node.get("en", "").strip() or not node.get("zh", "").strip():
            problems.append(f"{path}: bilingual field needs non-empty 'en' and 'zh'")
    seen = set()
    for group in hub.get("groups", []):
        for project in group.get("projects", []):
            slug = project.get("slug")
            if not slug or not REPO_PART.fullmatch(slug) or slug in (".", ".."):
                problems.append(f"invalid slug: {slug}")
            if slug in seen:
                problems.append(f"duplicate project {slug}")
            seen.add(slug)
            for key in ("slug", "name", "mark", "palette", "line", "stack", "status"):
                if key not in project:
                    problems.append(f"{slug}: missing {key}")
            if project.get("status") not in STATUS:
                problems.append(f"{slug}: status must be one of {sorted(STATUS)}")
            if "repo" in project:
                owner, _, name = str(project["repo"]).partition("/")
                if not REPO_PART.fullmatch(owner) or name != slug:
                    problems.append(f"{slug}: repo must be owner/{slug}")
    for repo in hub.get("moved", []):
        owner, _, name = str(repo).partition("/")
        if not REPO_PART.fullmatch(owner) or not REPO_PART.fullmatch(name) or name in (".", ".."):
            problems.append(f"moved: {repo!r} must be owner/name")
        elif name in seen:
            problems.append(f"moved: {name} is in the directory, set its repo instead")
    for slug in hub.get("selected", []):
        if slug not in seen:
            problems.append(f"selected project {slug} is missing")
    problems.extend(R.validate_flows(hub))
    return problems


REPO_PART = re.compile(r"[A-Za-z0-9._-]+")


STATUS = {
    "active": {"en": "Active", "zh": "持續開發"},
    "stable": {"en": "Stable", "zh": "穩定"},
    "early": {"en": "Early stage", "zh": "早期階段"},
    "paused": {"en": "Paused", "zh": "暫停開發"},
    "notes": {"en": "Notes", "zh": "筆記"},
    "utility": {"en": "Utility", "zh": "工具倉庫"},
    "toy": {"en": "Toy", "zh": "小玩具"},
}


def project_repo(project: dict) -> str:
    """owner/name on GitHub. A project stays under OWNER unless "repo" says otherwise."""
    return project.get("repo") or f"{R.OWNER}/{project['slug']}"


def project_pages(project: dict) -> dict:
    page = project.get("page")
    slug = project["slug"]
    if isinstance(page, dict):
        return page
    if isinstance(page, str):
        return {"en": page, "zh": page}
    root = R.site_root_for(project)
    base = "" if root == SITE_ROOT else root
    return {"en": f"{base}/{slug}/", "zh": f"{base}/{slug}/?lang=zh-TW"}


def absolute(url: str) -> str:
    return SITE_ROOT + url if url.startswith("/") else url


def moved_pages(hub: dict) -> dict:
    """Old path segment -> (name, Pages origin) for each page that now lives under another account."""
    moved = {}
    for group in hub["groups"]:
        for project in group["projects"]:
            root = R.site_root_for(project)
            if "page" in project:
                # A custom language route can still live on the project's Pages
                # site. Keep its legacy redirect; skip external README pages.
                prefix = f"{root}/{project['slug']}/"
                if not all(url.startswith(prefix) for url in project_pages(project).values()):
                    continue
            if root != SITE_ROOT:
                moved[project["slug"]] = (project["name"], root)
    for repo in hub.get("moved", []):
        name = repo.split("/")[1]
        origin = R.site_root_for({"repo": repo})
        if origin != SITE_ROOT:
            moved[name] = (name, origin)
    return moved


def per_lang_link(urls: dict, label: dict, cls: str = "") -> str:
    """Two anchors, one per language, so each language can point at its own URL."""
    c = f" {cls}" if cls else ""
    return (f'<a class="lang-en{c}" href="{R.href(urls["en"])}">{R.inline(label["en"])}</a>'
            f'<a class="lang-zh{c}" lang="zh-Hant" href="{R.href(urls["zh"])}">{R.inline(label["zh"])}</a>')


def render_card(project: dict) -> str:
    """Renders the HTML for an individual project tile on the hub page."""
    slug = project["slug"]
    urls = C.route(slug)
    status = project["status"]
    status_html = R.bi(STATUS[status], "span", f"project-status{' is-active' if status == 'active' else ''}")
    name = {"en": project["name"], "zh": project.get("name_zh", project["name"])}
    links = [per_lang_link(urls, {"en": "Project page →", "zh": "專案介紹 →"})]
    if "/cases/" not in project_pages(project)["en"]:
        links.append(per_lang_link(project_pages(project), {"en": "Project site", "zh": "專案網站"}))
    links.append(f'<a href="https://github.com/{project_repo(project)}">GitHub</a>')
    for link in project.get("links", []):
        links.append(R.anchor(link))
    return (
        f'<article class="project-card" id="p-{R.href(slug.lower())}">'
        f'<div class="project-head"><img src="tiles/{R.href(slug)}.svg" alt="" width="44" height="44" loading="lazy">'
        f'<div><h3>{per_lang_link(urls, name)}</h3>{status_html}</div></div>'
        f'{R.bi(project["line"], "p")}'
        f'<div class="project-links">{"".join(links)}</div>'
        f"</article>"
    )


def render_group_flow(flow: dict) -> str:
    """Introduce a group with a scenario and a link to the version reviewed."""
    return (
        f'<div class="section group-flow" id="{html.escape(flow["id"])}">'
        f'{R.heading({"title": flow["heading"], "intro": flow["intro"]})}'
        f'{R.render_flow_figure(flow, "en")}{R.render_flow_figure(flow, "zh")}'
        f'{C.source(flow.get("project"))}</div>'
    )


def render_hub(hub: dict) -> str:
    """Generates the full HTML string for the main directory page."""
    groups = hub["groups"]
    count = sum(len(g["projects"]) for g in groups)
    hero = hub["hero"]
    name = hub["name"]
    title_en = f'{name} · {R.text_of(hub["title"], "en")}'
    title_zh = f'{name} · {R.text_of(hub["title"], "zh")}'
    desc_en = R.text_of(hub["description"], "en").replace("{count}", str(count))
    desc_zh = R.text_of(hub["description"], "zh").replace("{count}", str(count))

    def fill(value):
        if R.is_bi(value):
            return {k: v.replace("{count}", str(count)) for k, v in value.items()}
        return value.replace("{count}", str(count)) if isinstance(value, str) else value

    nav_links = [f'<a href="#{g["id"]}">{R.bi(g["nav"])}</a>' for g in groups[:4]]
    if any(isinstance(item, dict) and not item.get("after") and not item.get("group")
           for item in (hub.get("flows") or [])):
        nav_links.append(f'<a href="#how">{R.bi({"en": "How it works", "zh": "運作方式"})}</a>')
    nav = "".join(nav_links)

    # hero visual: one row per group with its project count
    stack_cards = "".join(
        f'<a class="stack-card" href="#{g["id"]}"><span class="stack-icon">{i:02d}</span>'
        f'<span>{R.bi(g["title_short"], "strong")}<small>{R.bi(g["summary"])}</small></span>'
        f'<span class="stack-status">{len(g["projects"])}</span></a>'
        for i, g in enumerate(groups, 1)
    )
    visual_html = (
        '<div class="visual-wrap"><div class="panel">'
        f'<div class="panel-top"><span>{R.bi({"en": "Project directory", "zh": "專案目錄"})}</span>'
        f'<span class="live-dot">{R.bi({"en": f"{count} projects", "zh": f"{count} 個專案"})}</span></div>'
        f'<div class="stack">{stack_cards}</div></div></div>'
    )

    notes = "".join(R.bi(fill(n)) if R.is_bi(n) else f"<span>{R.inline(fill(n))}</span>" for n in hero.get("notes", []))
    buttons = R.button(hero["primary"], "button-primary")
    if hero.get("secondary"):
        buttons += R.button(hero["secondary"], "button-secondary")

    parts = [
        f'<section class="hero" id="top"><div class="hero-copy">'
        f'<div class="eyebrow">{R.bi(hero["eyebrow"])}</div>'
        f'{R.bi(fill(hero["headline"]), "h1")}{R.bi(fill(hero["lede"]), "p")}'
        f'<div class="button-row">{buttons}</div>'
        + (f'<div class="hero-notes">{notes}</div>' if notes else "")
        + f"</div>{visual_html}</section>"
    ]

    projects = {p["slug"]: p for group in groups for p in group["projects"]}
    selected = hub.get("selected", [])
    if selected:
        featured = "".join(
            f'<div>{R.anchor({"href": C.route(slug), "label": projects[slug]["name"] + " →"}, "pick")}'
            f'{R.bi(projects[slug]["line"], "p")}</div>' for slug in selected)
        parts.append(f'<section class="section featured" id="selected">'
                     f'<h2>{C.bi("Selected software", "軟體選作")}</h2>'
                     f'<div class="project-grid">{featured}</div></section>')

    stats = [dict(s, value=fill(s["value"])) for s in hub.get("stats", [])]
    if stats:
        cells = "".join(
            f'<div class="stat"><span class="stat-value">{R.inline(s["value"])}</span>'
            f'<span class="stat-label">{R.bi(s["label"])}</span></div>'
            for s in stats
        )
        parts.append(f'<div class="stats n{len(stats)}">{cells}</div>')

    flows = [flow for flow in hub.get("flows") or [] if isinstance(flow, dict)]
    for index, group in enumerate(groups):
        cards = "".join(render_card(p) for p in group["projects"])
        lead = "".join(render_group_flow(flow) for flow in flows if flow.get("group") == group["id"])
        inner = (f'{lead}<div class="section group" id="{group["id"]}">{R.heading(group)}'
                 f'<div class="project-grid">{cards}</div></div>')
        parts.append(f'<section class="tinted">{inner}</section>' if index % 2 else f"<section>{inner}</section>")

    about = hub.get("about")
    if about:
        quote = R.bi(about["quote"], "blockquote", "quote") if about.get("quote") else ""
        parts.insert(1,
            f'<section class="band" id="about"><div class="section problem-grid"><div>'
            f'<div class="section-kicker">{R.bi(about["kicker"])}</div>'
            f'{R.bi(about["title"], "h2")}'
            + "".join(R.bi(p, "p") for p in about["body"])
            + R.anchor({"href": {"en":"/experience/?lang=en#manufacturing","zh":"/experience/?lang=zh-TW#manufacturing"},
                        "label": {"en":"Manufacturing experience →","zh":"製造業經歷 →"}})
            + f"</div>{quote}</div></section>"
        )

    links = "".join(R.anchor(l) for l in hub.get("links", []))
    parts = R.place_flows(parts, hub)
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title_en,
        "url": HUB_URL,
        "description": desc_en,
        "author": {"@type": "Person", "name": "Ted Huang", "url": "https://www.ted-h.com"},
        "hasPart": [
            {"@type": "SoftwareSourceCode", "name": p["name"], "url": HUB_URL + "cases/" + p["slug"] + "/",
             "codeRepository": f"https://github.com/{project_repo(p)}"}
            for g in groups for p in g["projects"]
        ],
    }
    body = "\n".join(parts)
    flow_head = ""
    if hub.get("flows"):
        flow_head = '<link rel="stylesheet" href="flow.css">\n<script src="flow.js" defer></script>\n'
    return f"""<!doctype html>
<!-- Generated from hub.json by kit/render_hub.py. Edit hub.json, then re-render. -->
<html lang="en" data-lang="en" data-title-en="{R.attr(title_en)}" data-title-zh="{R.attr(title_zh)}" data-desc-en="{R.attr(desc_en)}" data-desc-zh="{R.attr(desc_zh)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="theme-color" content="{R.palette_of(hub)['ink']}">
<title>{html.escape(title_en)}</title>
<meta name="description" content="{R.attr(desc_en)}">
<link rel="canonical" href="{HUB_URL}">
<link rel="alternate" hreflang="en" href="{HUB_URL}">
<link rel="alternate" hreflang="zh-Hant" href="{HUB_URL}?lang=zh-TW">
<link rel="alternate" hreflang="x-default" href="{HUB_URL}">
<meta property="og:type" content="website">
<meta property="og:title" content="{R.attr(title_en)}">
<meta property="og:description" content="{R.attr(desc_en)}">
<meta property="og:url" content="{HUB_URL}">
<meta name="twitter:card" content="summary">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="styles.css">
<script src="lang.js"></script>
<script src="app.js" defer></script>
{flow_head}<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
<a class="skip-link" href="#main">{R.bi({"en": "Skip to content", "zh": "跳到主要內容"})}</a>
<header class="site-header"><div class="header-inner">
<a class="brand" href="#top"><img src="logo.svg" alt="" width="36" height="36"><span>{html.escape(name)}</span></a>
<button class="menu-button" type="button" aria-expanded="false" aria-controls="site-navigation">{R.bi({"en": "Menu", "zh": "選單"})}</button>
<nav class="site-nav" id="site-navigation" aria-label="Primary">
{nav}
<div class="language-switch" role="group" aria-label="Language / 語言"><button type="button" data-language="en" aria-pressed="true">EN</button><button type="button" data-language="zh" aria-pressed="false">繁中</button></div>
<a class="github-link" href="https://github.com/{R.OWNER}">{R.GITHUB_SVG}<span>GitHub</span></a>
</nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="site-footer"><div class="footer-inner">
<div><div class="footer-brand"><img src="logo.svg" alt="" width="32" height="32"><span>{html.escape(name)}</span></div>
{R.bi(hub["title"], "p")}
<p>{R.bi({"en": "Reviewed", "zh": "最近校對"})} {html.escape(hub.get("verified", ""))} · © <span data-year>2026</span></p></div>
<div class="footer-links">{links}</div>
</div></footer>
</body>
</html>
"""


def render_404(hub: dict) -> str:
    # moved.js first: a deeper link under a moved page forwards before anything paints.
    moved = '<script src="/moved.js"></script>\n' if moved_pages(hub) else ""
    return f"""<!doctype html>
<html lang="en" data-lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="robots" content="noindex">
<title>{html.escape(hub["name"])} · 404</title>
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/styles.css">
{moved}<script src="/lang.js"></script>
</head>
<body>
<main class="notfound">
<div class="eyebrow">404</div>
{R.bi({"en": "This page does not exist.", "zh": "找不到這個頁面。"}, "h2")}
<p><a class="button button-primary" href="/">{R.bi({"en": "All projects", "zh": "全部專案"})}</a></p>
</main>
</body>
</html>
"""


def render_moved(name: str, url: str) -> str:
    """Stand-in at the old address of a page that moved with its repository. moved.js
    forwards with the rest of the path and the query; the refresh covers a browser
    without scripts."""
    return f"""<!doctype html>
<html lang="en" data-lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>{html.escape(name)} has moved</title>
<link rel="canonical" href="{R.href(url)}">
<script src="/moved.js"></script>
<meta http-equiv="refresh" content="0; url={R.href(url)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/styles.css">
<script src="/lang.js"></script>
</head>
<body>
<main class="notfound">
<div class="eyebrow">{html.escape(name)}</div>
{R.bi({"en": "This page has moved.", "zh": "這個頁面已經搬家了。"}, "h2")}
<p><a class="button button-primary" href="{R.href(url)}">{R.bi({"en": "Open the new page", "zh": "前往新頁面"})}</a></p>
</main>
</body>
</html>
"""


# Written to site/moved.js only when a page has moved; {moved} maps each old path
# segment to the Pages origin it moved to.
MOVED_JS = """/* Generated from hub.json by kit/render_hub.py. Sends a visitor of a page that
   moved to another account's GitHub Pages site there, keeping the rest of the
   path, the ?lang= choice and the #hash. */
(function () {
  var moved = {moved};
  var path = window.location.pathname;
  var slug = path.split("/")[1];
  if (Object.prototype.hasOwnProperty.call(moved, slug) && moved[slug] !== window.location.origin) {
    window.location.replace(moved[slug] + path + window.location.search + window.location.hash);
  }
})();
"""


PAGES_WORKFLOW = R.PAGES_WORKFLOW

# Appended to styles.css only when a flow opens a project group.
GROUP_FLOW_CSS = """
/* A diagram that opens a project group sits in the group's band, above its
.group-flow { padding-bottom: 0; }
.group-flow + .group { padding-top: 0; }

.group-rule {
  width: 56px;
  height: 0;
  margin: 76px 0;
  border: 0;
  border-top: 2px solid var(--kicker);
}

.group-flow .section-heading h2 { text-wrap: balance; }
.group-flow .section-heading p { text-wrap: pretty; }

@media (max-width: 620px) {
  .group-rule { margin: 56px 0; }
}
"""


def main(argv: list[str]) -> int:
    """CLI entrypoint for rendering the project hub."""
    global SITE_ROOT, HUB_URL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=KIT.parent)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--site-owner", choices=("teddashh", "ted-h-com"), default="teddashh")
    args = parser.parse_args(argv[1:])
    root = args.root.resolve()
    check_only = args.check
    SITE_ROOT = f"https://{args.site_owner}.github.io"
    HUB_URL = SITE_ROOT + "/"
    hub = json.loads((root / "hub.json").read_text(encoding="utf-8"))
    problems = validate(hub)
    if problems:
        print(f"hub.json: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
        return 1
    cases = json.loads((KIT / "cases.json").read_text(encoding="utf-8"))
    for group in hub["groups"]:
        for p in group["projects"]:
            slug = p["slug"]
            for key in C.FIELDS:
                pair = cases.get(slug, {}).get(key, {})
                if not R.is_bi(pair) or not all(pair[lang].strip() for lang in ("en", "zh")):
                    print(f"cases.json: {slug} needs bilingual {key}")
                    return 1
    page = render_hub(hub)
    if check_only:
        print("hub.json: ok (check only)")
        return 0
    site = root / "site"
    if site.exists():
        shutil.rmtree(site)
    (site / "tiles").mkdir(parents=True)
    pal = R.palette_of(hub)
    theme = ":root {\n" + "".join(f"  --{k.replace('accent2', 'accent-2')}: {v};\n" for k, v in pal.items()) + "}\n\n"
    css = theme + (KIT / "base.css").read_text(encoding="utf-8") + (KIT / "hub.css").read_text(encoding="utf-8")
    if hub.get("flows"):
        css += R.flow_map(pal)
    if any(isinstance(flow, dict) and flow.get("group") for flow in hub.get("flows") or []):
        css += GROUP_FLOW_CSS
    css += (KIT / "professional.css").read_text(encoding="utf-8")
    (site / "styles.css").write_text(css, encoding="utf-8")
    shutil.copyfile(KIT / "lang.js", site / "lang.js")
    shutil.copyfile(KIT / "app.js", site / "app.js")
    if hub.get("flows"):
        shutil.copyfile(KIT / "flow.js", site / "flow.js")
        shutil.copyfile(KIT / "flow.css", site / "flow.css")
    (site / "index.html").write_text(page, encoding="utf-8")
    (site / "404.html").write_text(render_404(hub), encoding="utf-8")
    moved = moved_pages(hub)
    if moved:
        origins = {slug: origin for slug, (_, origin) in sorted(moved.items())}
        (site / "moved.js").write_text(MOVED_JS.replace("{moved}", json.dumps(origins)), encoding="utf-8")
        for slug, (name, origin) in moved.items():
            (site / slug).mkdir(exist_ok=True)
            (site / slug / "index.html").write_text(render_moved(name, f"{origin}/{slug}/"), encoding="utf-8")
    (site / "logo.svg").write_text(R.logo_svg(hub["mark"], pal, 48), encoding="utf-8")
    (site / "favicon.svg").write_text(R.logo_svg(hub["mark"], pal, 64), encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    (site / "experience").mkdir()
    career = experience.career(SITE_ROOT, CSP, {p["slug"]: p for g in hub["groups"] for p in g["projects"]})
    (site / "experience" / "index.html").write_text(career, encoding="utf-8")
    urls = [HUB_URL, HUB_URL + "experience/"]
    for group in hub["groups"]:
        for project in group["projects"]:
            ppal = R.palette_of({"palette": project["palette"]})
            (site / "tiles" / f'{project["slug"]}.svg').write_text(R.logo_svg(project["mark"], ppal, 44), encoding="utf-8")
            slug = project["slug"]
            folder = site / "cases" / slug
            folder.mkdir(parents=True)
            study = C.content(project, cases[slug], group, project_pages(project), project_repo(project),
                              STATUS[project["status"]], SITE_ROOT, hub.get("verified", ""), CSP)
            (folder / "index.html").write_text(study, encoding="utf-8")
            urls.append(HUB_URL + "cases/" + slug + "/")
            page_url = project_pages(project)["en"]
            if page_url.startswith("/"):  # a sitemap lists only pages on this site
                urls.append(SITE_ROOT + page_url)
    (site / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {HUB_URL}sitemap.xml\n", encoding="utf-8")
    lastmod = f"<lastmod>{hub['verified']}</lastmod>" if hub.get("verified") else ""
    (site / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{html.escape(u)}</loc>{lastmod}</url>\n" for u in urls)
        + "</urlset>\n",
        encoding="utf-8",
    )
    wf = root / ".github" / "workflows" / "pages.yml"
    if not wf.exists():
        wf.parent.mkdir(parents=True, exist_ok=True)
        wf.write_text(R.workflow_for({"default_branch": "main", "pages_extra": {"paths": ["hub.json", "kit/**"]}}), encoding="utf-8")
    print(f"rendered {site}/index.html ({len(page):,} bytes, {sum(len(g['projects']) for g in hub['groups'])} projects)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except R.PageError as exc:
        print(f"error: {exc}")
        sys.exit(1)
