"""Actualiza la sección de actividad reciente del README.

Lee los eventos de GitHub del usuario (commits, pull requests, issues,
releases y repositorios nuevos) en cualquier repositorio y los escribe
entre los marcadores <!--ACTIVITY:START--> y <!--ACTIVITY:END-->.

Si existe ACTIVITY_TOKEN (token personal del usuario) también se cuentan
los repositorios privados, pero sin mostrar su nombre ni sus mensajes.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "juanpa2191")
TOKEN = os.environ.get("ACTIVITY_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
PERSONAL = bool(os.environ.get("ACTIVITY_TOKEN"))
README = os.environ.get("README_PATH", "README.md")
MAX_ITEMS = int(os.environ.get("MAX_ITEMS", "12"))
START, END = "<!--ACTIVITY:START-->", "<!--ACTIVITY:END-->"
API = "https://api.github.com"


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER + "-readme",
        **({"Authorization": "Bearer " + TOKEN} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_events():
    if os.environ.get("EVENTS_FILE"):  # pruebas locales
        return json.load(open(os.environ["EVENTS_FILE"], encoding="utf-8"))
    path = f"/users/{USER}/events" if PERSONAL else f"/users/{USER}/events/public"
    events = []
    for page in (1, 2, 3):
        batch = get(f"{path}?per_page=100&page={page}")
        events += batch
        if len(batch) < 100:
            break
    return events


def push_commits(ev):
    p = ev["payload"]
    if p.get("commits"):
        return [(c["sha"], c["message"]) for c in p["commits"]]
    # La API de eventos ya no siempre trae la lista de commits: se reconstruye.
    if os.environ.get("EVENTS_FILE"):
        return [(p.get("head", ""), "")]
    try:
        cmp = get(f"/repos/{ev['repo']['name']}/compare/{p['before']}...{p['head']}")
        return [(c["sha"], c["commit"]["message"]) for c in cmp.get("commits", [])]
    except (urllib.error.HTTPError, KeyError):
        return [(p.get("head", ""), "")]


def when(iso):
    days = (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days
    if days <= 0:
        return "hoy"
    if days == 1:
        return "ayer"
    return f"hace {days} días"


def esc(text):
    text = text.splitlines()[0].strip() if text else ""
    text = re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text)
    return text[:72] + ("…" if len(text) > 72 else "")


def describe(ev):
    repo = ev["repo"]["name"]
    url = f"https://github.com/{repo}"
    link = f"[{repo}]({url})"
    p, t = ev.get("payload", {}), ev["type"]

    if not ev.get("public", True):
        if t == "PushEvent":
            n = len(p.get("commits") or []) or p.get("size") or 1
            return f"Hizo {n} commit{'s' if n != 1 else ''} en un repositorio privado"
        return None

    if t == "PushEvent":
        branch = p.get("ref", "").replace("refs/heads/", "")
        commits = push_commits(ev)
        if not commits:
            return None
        sha, msg = commits[-1]
        n = len(commits)
        first = f"[`{sha[:7]}`]({url}/commit/{sha})" + (f" {esc(msg)}" if msg else "")
        extra = f" y {n - 1} más" if n > 1 else ""
        return f"Commit {first}{extra} en {link} (`{branch}`)"
    if t == "PullRequestEvent":
        pr = p["pull_request"]
        action = {"opened": "Abrió", "closed": "Fusionó" if pr.get("merged") else "Cerró",
                  "reopened": "Reabrió"}.get(p.get("action"))
        if action:
            return f"{action} el PR [#{pr['number']} {esc(pr['title'])}]({pr['html_url']}) en {link}"
    if t == "IssuesEvent":
        i = p["issue"]
        action = {"opened": "Abrió", "closed": "Cerró", "reopened": "Reabrió"}.get(p.get("action"))
        if action:
            return f"{action} el issue [#{i['number']} {esc(i['title'])}]({i['html_url']}) en {link}"
    if t == "PullRequestReviewEvent":
        pr = p["pull_request"]
        return f"Revisó el PR [#{pr['number']} {esc(pr['title'])}]({pr['html_url']}) en {link}"
    if t == "ReleaseEvent" and p.get("action") == "published":
        r = p["release"]
        return f"Publicó la versión [{esc(r.get('name') or r['tag_name'])}]({r['html_url']}) de {link}"
    if t == "CreateEvent" and p.get("ref_type") == "repository":
        return f"Creó el repositorio {link}"
    if t == "ForkEvent":
        return f"Hizo fork de {link}"
    return None


def build(events):
    lines = []
    for ev in events:
        text = describe(ev)
        if text:
            lines.append(f"| {when(ev['created_at'])} | {text} |")
        if len(lines) >= MAX_ITEMS:
            break
    if not lines:
        return "_Sin actividad pública reciente._"
    return "\n".join(["| Cuándo | Qué |", "|---|---|", *lines])


def main():
    body = build(fetch_events())
    text = open(README, encoding="utf-8").read()
    pattern = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
    if not pattern.search(text):
        sys.exit(f"No encontré los marcadores {START} / {END} en {README}")
    new = pattern.sub(lambda _: f"{START}\n{body}\n{END}", text)
    if new != text:
        open(README, "w", encoding="utf-8").write(new)
        print("README actualizado")
    else:
        print("Sin cambios")


if __name__ == "__main__":
    main()
