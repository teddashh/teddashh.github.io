"""Career narrative shared by both Pages hosts."""
import json
from pathlib import Path

import render as R
from case_pages import bi, route

DATA = json.loads(Path(__file__).with_name("experience.json").read_text(encoding="utf-8"))


def career(origin, csp, projects):
    d = DATA
    url = origin + "/experience/"
    title, desc = d["title"], d["headline"]
    chapters = []
    toc = []
    for i, part in enumerate(d["sections"], 1):
        anchor = R.attr(part["id"])
        number = f"{i:02d}"
        toc.append(f'<a href="#{anchor}">{number} · {R.bi(part["title"])}</a>')
        items = []
        cases = []
        for entry in part["items"]:
            links = []
            for slug in entry["links"]:
                project = projects[slug]
                links.append(R.anchor({"href": route(slug), "label": {
                    "en": project["name"] + " case study →",
                    "zh": project.get("name_zh", project["name"]) + " 專案案例 →"}}))
            key = R.attr(entry["id"])
            period = R.bi(entry.get("period"), "div", "byline")
            detail = R.bi(entry.get("detail"), "p", "detail")
            if period:
                cases.append(f'<a href="#{key}">{R.bi(entry["title"])}</a>')
            items.append(f'<section id="{key}">{period}{R.bi(entry["title"], "h3")}{R.bi(entry["body"], "p")}{detail}{"".join(links)}</section>')
        case_links = '<nav class="project-contents">' + "".join(cases) + "</nav>" if cases else ""
        chapters.append(f"""<article id="{anchor}">
        <header><div class="section-kicker">{number} &nbsp; {R.bi(part["era"])}</div>
        {R.bi(part["title"], "h2")}{R.bi(part["role"], "p", "role")}{case_links}</header>
        <div>{''.join(items)}</div></article>""")
    reading = "".join(R.anchor(item) for item in d["reading"])
    return f"""<!doctype html>
<html lang="en" data-lang="en" data-title-en="{R.attr(title['en'])}" data-title-zh="{R.attr(title['zh'])}"
data-desc-en="{R.attr(desc['en'])}" data-desc-zh="{R.attr(desc['zh'])}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<title>{R.attr(title['en'])}</title>
<meta name="description" content="{R.attr(desc['en'])}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{url}?lang=en">
<link rel="alternate" hreflang="zh-Hant" href="{url}?lang=zh-TW">
<link rel="icon" href="/favicon.svg">
<link rel="stylesheet" href="/styles.css">
<script src="/lang.js"></script><script src="/app.js" defer></script>
</head>
<body class="career">
<a class="skip-link" href="#main">{bi('Skip to content','跳到主要內容')}</a>
<header class="site-header"><div class="header-inner">
<a href="/" class="brand"><img src="/logo.svg" width="36" height="36" alt="">Ted Huang</a>
<div class="language-switch" role="group" aria-label="Language / 語言">
<button type="button" data-language="en" aria-pressed="true">EN</button>
<button type="button" data-language="zh" aria-pressed="false">繁中</button></div>
</div></header>
<main id="main" class="section">
<div class="opening"><div><div class="eyebrow">Ted Huang · {bi("Selected work","職涯與作品")}</div>
{R.bi(d["headline"],"h1")}{R.bi(d["lead"],"p","lead")}{R.bi(d["intro"],"p")}</div>
<nav>{''.join(toc)}</nav></div>
{''.join(chapters)}
<footer><h2>{bi("Selected writing","文章選讀")}</h2>{reading}
<div><a href="/">{bi("Project directory","完整專案目錄")}</a> · <a href="https://www.linkedin.com/in/teddashh/">LinkedIn</a> · <a href="mailto:ted@ted-h.com">ted@ted-h.com</a></div>
</footer></main></body></html>
"""
