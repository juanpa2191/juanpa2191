"""Gráficos propios armados con los commits del usuario en sus repos públicos.

- commits-calendar(.svg / -dark.svg): calendario del último año con racha actual y más larga
- commits-hours(.svg / -dark.svg): a qué hora del día hace commits

No usa el calendario de contribuciones del perfil (que GitHub oculta si el perfil
es privado): cuenta los commits del autor repo por repo.
"""

import json
import os
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape

USER = os.environ.get("GH_USER", "juanpa2191")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "dist")
TZ = timezone(timedelta(hours=-5))  # Bogotá
API = "https://api.github.com"
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

THEMES = {
    "": {"title": "#512BD4", "text": "#1F2328", "muted": "#57606A",
         "levels": ["#EBEDF0", "#D9D2FB", "#B3A4F6", "#8268EC", "#512BD4"]},
    "-dark": {"title": "#A594F9", "text": "#E6EDF3", "muted": "#8B949E",
              "levels": ["#161B22", "#2E2459", "#4A3A96", "#7560DC", "#A594F9"]},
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


def paged(path):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        try:
            batch = get(f"{path}{sep}per_page=100&page={page}")
        except urllib.error.HTTPError as e:
            if e.code in (404, 409):  # repo vacío
                return out
            raise
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def commit_times(today):
    """Fechas y horas locales de los commits del último año."""
    if os.environ.get("COMMITS_FILE"):  # pruebas locales
        raw = json.load(open(os.environ["COMMITS_FILE"], encoding="utf-8"))
    else:
        since_d = today - timedelta(days=371)
        since = since_d.isoformat() + "T00:00:00Z"
        raw = []
        for r in paged(f"/users/{USER}/repos?type=owner"):
            if r.get("fork") or r.get("pushed_at", "") < since:
                continue
            seen = set()
            for c in paged(f"/repos/{r['full_name']}/commits?author={USER}&since={since}"):
                if c["sha"] not in seen:
                    seen.add(c["sha"])
                    raw.append(c["commit"]["author"]["date"])
    return [datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(TZ) for t in raw]


def streaks(days, today):
    active = set(days)
    longest = run = 0
    d = min(active) if active else today
    while d <= today:
        run = run + 1 if d in active else 0
        longest = max(longest, run)
        d += timedelta(days=1)
    current = 0
    d = today if today in active else today - timedelta(days=1)
    while d in active:
        current += 1
        d -= timedelta(days=1)
    return current, longest


def level(n, top):
    if n == 0:
        return 0
    r = n / top
    return 1 if r <= 0.25 else 2 if r <= 0.5 else 3 if r <= 0.75 else 4


def head(w, h, label):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">',
        f"<style>text{{font-family:{FONT}}}"
        "@keyframes in{from{opacity:0}to{opacity:1}}"
        "@keyframes up{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
        ".c{animation:in .35s ease-out both}"
        ".b{transform-box:fill-box;transform-origin:bottom;animation:up .6s cubic-bezier(.2,.7,.2,1) both}"
        "@media (prefers-reduced-motion:reduce){.c,.b{animation:none}}</style>",
    ]


def calendar(times, today, c):
    per_day = Counter(t.date() for t in times)
    start = today - timedelta(days=today.weekday() + 1 + 52 * 7)  # domingo de hace 52 semanas
    if (today - start).days >= 371:
        start += timedelta(days=7)
    total = sum(n for d, n in per_day.items() if start <= d <= today)
    top = max([n for d, n in per_day.items() if start <= d <= today] or [0])
    cur, best = streaks([d for d in per_day if d <= today], today)

    cell, gap, x0, y0 = 11, 3, 34, 106
    weeks = (today - start).days // 7 + 1
    w, h = x0 + weeks * (cell + gap) + 20, y0 + 7 * (cell + gap) + 34
    p = head(w, h, f"{total} commits en el último año. Racha actual {cur} días, más larga {best} días")
    p.append(f'<text x="20" y="34" font-size="17" font-weight="600" fill="{c["title"]}">Mis commits del último año</text>')
    p.append(f'<text x="20" y="62" font-size="14" fill="{c["muted"]}"><tspan font-size="22" font-weight="700" fill="{c["text"]}">{total}</tspan> commits</text>')
    right = w - 20
    for x, n, label in ((right - 170, cur, "racha actual"), (right, best, "racha más larga")):
        p.append(f'<text x="{x}" y="58" font-size="20" font-weight="700" text-anchor="end" fill="{c["text"]}">{n} {"día" if n == 1 else "días"}</text>')
        p.append(f'<text x="{x}" y="75" font-size="11" text-anchor="end" fill="{c["muted"]}">{label}</text>')
    for i, name in ((1, "lun"), (3, "mié"), (5, "vie")):
        p.append(f'<text x="{x0 - 6}" y="{y0 + i * (cell + gap) + 9}" font-size="10" text-anchor="end" fill="{c["muted"]}">{name}</text>')
    last_month = None
    for wk in range(weeks):
        first = start + timedelta(days=wk * 7)
        if first.month != last_month and first.day <= 7 and wk < weeks - 1:
            p.append(f'<text x="{x0 + wk * (cell + gap)}" y="{y0 - 7}" font-size="10" fill="{c["muted"]}">{MONTHS[first.month - 1]}</text>')
            last_month = first.month
        cells = []
        for dow in range(7):
            d = first + timedelta(days=dow)
            if d > today:
                break
            n = per_day.get(d, 0)
            tip = f"{n} commit{'s' if n != 1 else ''} el {d.day} {MONTHS[d.month - 1]} {d.year}"
            cells.append(f'<rect x="{x0 + wk * (cell + gap)}" y="{y0 + dow * (cell + gap)}" width="{cell}" height="{cell}" rx="2" '
                         f'fill="{c["levels"][level(n, top)]}"><title>{tip}</title></rect>')
        p.append(f'<g class="c" style="animation-delay:{wk * 0.018:.3f}s">' + "".join(cells) + "</g>")
    ly = h - 16
    lx = right - 5 * (cell + gap) - 34
    p.append(f'<text x="{lx - 6}" y="{ly + 9}" font-size="10" text-anchor="end" fill="{c["muted"]}">Menos</text>')
    for i, col in enumerate(c["levels"]):
        p.append(f'<rect x="{lx + i * (cell + gap)}" y="{ly}" width="{cell}" height="{cell}" rx="2" fill="{col}"/>')
    p.append(f'<text x="{lx + 5 * (cell + gap) + 3}" y="{ly + 9}" font-size="10" fill="{c["muted"]}">Más</text>')
    p.append("</svg>")
    return "\n".join(p)


def hours(times, c):
    per_hour = Counter(t.hour for t in times)
    top = max(per_hour.values() or [0])
    peak = max(range(24), key=lambda hr: per_hour.get(hr, 0)) if top else None
    w, h = 460, 190
    x0, base, bw, gap, maxh = 24, 150, 14, 3.6, 82
    label = f"Commits por hora del día; la hora pico es las {peak}:00" if peak is not None else "Sin commits"
    p = head(w, h, label)
    p.append(f'<text x="24" y="36" font-size="17" font-weight="600" fill="{c["title"]}">A qué hora hago commits</text>')
    if peak is not None:
        p.append(f'<text x="24" y="58" font-size="13" fill="{c["muted"]}">Más activo a las <tspan font-weight="700" fill="{c["text"]}">{peak}:00</tspan> (hora de Colombia)</text>')
    for hr in range(24):
        n = per_hour.get(hr, 0)
        bh = max(2, round(maxh * n / top)) if top else 2
        x = x0 + hr * (bw + gap)
        col = c["levels"][4] if hr == peak else c["levels"][2 if n else 0]
        p.append(f'<rect class="b" style="animation-delay:{hr * 0.03:.2f}s" x="{x:.1f}" y="{base - bh}" width="{bw}" height="{bh}" rx="2" fill="{col}">'
                 f'<title>{n} commit{"s" if n != 1 else ""} a las {hr}:00</title></rect>')
    for hr in (0, 6, 12, 18, 23):
        p.append(f'<text x="{x0 + hr * (bw + gap) + bw / 2:.1f}" y="{base + 18}" font-size="10" text-anchor="middle" fill="{c["muted"]}">{hr}h</text>')
    p.append("</svg>")
    return "\n".join(p)


def main():
    today = datetime.now(TZ).date()
    if os.environ.get("TODAY"):
        today = date.fromisoformat(os.environ["TODAY"])
    times = commit_times(today)
    os.makedirs(OUT, exist_ok=True)
    for suffix, colors in THEMES.items():
        with open(os.path.join(OUT, f"commits-calendar{suffix}.svg"), "w", encoding="utf-8") as f:
            f.write(calendar(times, today, colors))
        with open(os.path.join(OUT, f"commits-hours{suffix}.svg"), "w", encoding="utf-8") as f:
            f.write(hours(times, colors))
    print(f"{len(times)} commits en el último año")


if __name__ == "__main__":
    main()
