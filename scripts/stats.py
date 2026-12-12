"""Genera la tarjeta de estadísticas del año en curso (clara y oscura).

Usa la búsqueda de GitHub sobre repositorios públicos, así que no depende
del calendario de contribuciones del perfil.
"""

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

USER = os.environ.get("GH_USER", "juanpa2191")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "dist")
YEAR = int(os.environ.get("YEAR", datetime.now(timezone.utc).year))
API = "https://api.github.com"

THEMES = {
    "stats-year.svg": {"title": "#512BD4", "text": "#1F2328", "muted": "#57606A", "line": "#D0D7DE"},
    "stats-year-dark.svg": {"title": "#A594F9", "text": "#E6EDF3", "muted": "#8B949E", "line": "#30363D"},
}


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER + "-readme",
        **({"Authorization": "Bearer " + TOKEN} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search_count(kind, query):
    q = urllib.parse.quote(query)
    return get(f"/search/{kind}?q={q}&per_page=1")["total_count"]


def collect():
    if os.environ.get("STATS_FILE"):  # pruebas locales
        return json.load(open(os.environ["STATS_FILE"], encoding="utf-8"))
    span = f"{YEAR}-01-01..{YEAR}-12-31"
    repos = []
    page = 1
    while True:
        batch = get(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    return {
        "commits": search_count("commits", f"author:{USER} author-date:{span}"),
        "prs": search_count("issues", f"author:{USER} type:pr created:{span}"),
        "issues": search_count("issues", f"author:{USER} type:issue created:{span}"),
        "active_repos": sum(1 for r in repos if not r.get("fork") and r.get("pushed_at", "")[:4] == str(YEAR)),
        "new_repos": sum(1 for r in repos if not r.get("fork") and r.get("created_at", "")[:4] == str(YEAR)),
        "stars": sum(r.get("stargazers_count", 0) for r in repos if not r.get("fork")),
    }


def fmt(n):
    return f"{n:,}".replace(",", ".")


def card(data, c):
    rows = [
        ("Pull requests", data["prs"]),
        ("Issues", data["issues"]),
        ("Repos con actividad", data["active_repos"]),
        ("Repos nuevos", data["new_repos"]),
        ("Estrellas", data["stars"]),
    ]
    w, h = 460, 190
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="Estadísticas de GitHub en {YEAR}: {data["commits"]} commits">',
        "<style>text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}"
        "@keyframes in{from{opacity:0}to{opacity:1}}.row{animation:in .5s ease-out both}"
        "@media (prefers-reduced-motion:reduce){.row{animation:none}}</style>",
        f'<text x="24" y="36" font-size="17" font-weight="600" fill="{c["title"]}">Mi {YEAR} en GitHub</text>',
        f'<text x="24" y="104" font-size="54" font-weight="700" fill="{c["text"]}">{fmt(data["commits"])}</text>',
        f'<text x="26" y="130" font-size="14" fill="{c["muted"]}">commits públicos</text>',
        f'<line x1="200" y1="56" x2="200" y2="166" stroke="{c["line"]}"/>',
    ]
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 23
        parts.append(
            f'<g class="row" style="animation-delay:{0.15 + i * 0.12:.2f}s">'
            f'<text x="222" y="{y}" font-size="14" fill="{c["muted"]}">{escape(label)}</text>'
            f'<text x="436" y="{y}" font-size="14" font-weight="600" text-anchor="end" fill="{c["text"]}">{fmt(value)}</text></g>'
        )
    stamp = datetime.now(timezone(timedelta(hours=-5))).strftime("%d/%m/%Y")
    parts.append(f'<text x="24" y="172" font-size="11" fill="{c["muted"]}">Actualizado el {stamp}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    data = collect()
    os.makedirs(OUT, exist_ok=True)
    for name, colors in THEMES.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(card(data, colors))
    print(json.dumps(data))


if __name__ == "__main__":
    main()
