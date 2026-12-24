"""Bilingual, static case studies. All assets stay on the current Pages host."""
import json
from pathlib import Path

import render as R

KIT = Path(__file__).resolve().parent
MODELS = json.loads((KIT / "workflows.json").read_text(encoding="utf-8"))
FIELDS = {
    "problem": ("The problem", "問題"),
    "decision": ("Design decision", "設計取捨"),
    "result": ("Results", "實作成果"),
    "limit": ("Scope and limits", "適用範圍與限制"),
}


def bi(en, zh):
    return R.bi({"en": en, "zh": zh})


def route(slug):
    base = f"/cases/{slug}/"
    return {"en": base + "?lang=en", "zh": base + "?lang=zh-TW"}


def source(slug):
    if slug not in MODELS:
        return ""
    href = R.href(MODELS[slug]["source"])
    return f'<a class="evidence" href="{href}">{bi("Workflow source", "流程依據")} ↗</a>'


def diagram(slug):
    if slug not in MODELS:
        return ""
    model = MODELS[slug]

    def path(key):
        steps = "".join(f'<li>{R.bi(step)}</li>' for step in model[key])
        return f'<ol class="chain">{steps}</ol>'

    return f"""<figure class="scenario">
    {R.bi(model['title'], 'h2')}
    {path('reader')}
    <figcaption>{R.bi(model['limit'])}</figcaption>
    <details><summary>{bi("Technical steps and source", "技術流程與出處")}</summary>
    {path('engineering')}{source(slug)}</details>
    </figure>"""


def content(project, case, group, pages, repo, status, origin, date, csp):
    slug = project["slug"]
    name = {"en": project["name"], "zh": project.get("name_zh", project["name"])}
    title = {lang: R.text_of(name, lang) + " · Ted Huang" for lang in name}
    desc = {lang: R.text_of(project["line"], lang) for lang in name}
    url = f"{origin}/cases/{slug}/"
    actions = []
    if "/cases/" not in pages["en"]:
        actions.append(R.button({"href": pages, "label": {"en": "Project site", "zh": "專案網站"}}, "button-primary"))
    actions.append(f'<a class="button button-secondary" href="https://github.com/{R.href(repo)}">GitHub ↗</a>')
    actions.extend(R.anchor(link, "extra") for link in project.get("links", []))
    fields = []
    tech = ""
    if slug not in {"zhan-dou-tuo-luo", "reset-therapy", "freeworkshop-issue-assets", "idn-homograph-example"}:
        tech = f'<strong>{bi("Key technologies", "關鍵技術")}</strong><p>{R.inline(project["stack"])}</p>'
    for key, labels in FIELDS.items():
        fields.append(f'<section><h2>{bi(*labels)}</h2>{R.bi(case[key], "p")}</section>')
        if key == "decision":
            fields.append(diagram(slug))
    projects = group["projects"]
    other = projects[(projects.index(project) + 1) % len(projects)]
    following = R.anchor({"href": route(other["slug"]), "label": {
        "en": "Next · " + other["name"] + " →", "zh": "下一篇 · " + other.get("name_zh", other["name"]) + " →"}})
    back = R.anchor({"href": {"en": "/?lang=en#p-" + slug.lower(), "zh": "/?lang=zh-TW#p-" + slug.lower()},
                     "label": {"en": "← Project directory", "zh": "← 專案目錄"}})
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
<body class="study">
<header class="site-header"><div class="header-inner">
<a href="/" class="brand"><img src="/logo.svg" width="36" height="36" alt="">Ted Huang</a>
<div class="language-switch" role="group" aria-label="Language / 語言"><button type="button" data-language="en" aria-pressed="true">EN</button><button type="button" data-language="zh" aria-pressed="false">繁中</button></div>
</div></header>
<main>
<nav>{back}</nav>
<article>
<header><img src="/tiles/{slug}.svg" width="54" height="54" alt="">
<div class="byline">{R.bi(group['title_short'])} · {R.bi(status)}</div>
{R.bi(name, 'h1')}{R.bi(project['line'], 'p')}
<div class="button-row">{''.join(actions)}</div></header>
{''.join(fields)}
<footer>{tech}
<small>{bi("Reviewed", "資料校對")} {R.attr(date)} · {R.inline(repo)}</small></footer>
</article>
<nav>{back}{following}</nav>
</main></body></html>
"""
