import datetime as dt
import json
import os
import sys
import urllib.request

LOGIN = os.environ.get("GH_LOGIN", "etknorr")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "assets"

BG = "#0d1117"
BORDER = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
ACCENT = "#39d353"
LEVELS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        body = json.load(resp)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]["user"]


YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalPullRequestContributions
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def fetch():
    created = gql("query($login: String!) { user(login: $login) { createdAt } }", login=LOGIN)["createdAt"]
    start = dt.date.fromisoformat(created[:10])
    today = dt.datetime.now(dt.timezone.utc).date()
    days, prs = {}, 0
    cursor = start
    while cursor <= today:
        end = min(dt.date(cursor.year, 12, 31), today)
        c = gql(YEAR_QUERY, login=LOGIN, **{"from": f"{cursor}T00:00:00Z", "to": f"{end}T23:59:59Z"})["contributionsCollection"]
        prs += c["totalPullRequestContributions"]
        for week in c["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
        cursor = dt.date(cursor.year + 1, 1, 1)
    return days, prs, today


def streaks(days, today):
    longest = run = 0
    for day in sorted(days):
        run = run + 1 if days[day] else 0
        longest = max(longest, run)
    current, day = 0, today
    if not days.get(day):
        day -= dt.timedelta(days=1)
    while days.get(day):
        current += 1
        day -= dt.timedelta(days=1)
    return current, longest


def stats_svg(days, prs, today):
    year_ago = today - dt.timedelta(days=364)
    current, longest = streaks(days, today)
    items = [
        ("All-time contributions", f"{sum(days.values()):,}"),
        ("Last 12 months", f"{sum(v for d, v in days.items() if d >= year_ago):,}"),
        (f"{today.year} so far", f"{sum(v for d, v in days.items() if d.year == today.year):,}"),
        ("Current streak", f"{current} days"),
        ("Longest streak", f"{longest} days"),
        ("Busiest day", f"{max(days.values()):,}"),
    ]
    w, h, cols = 840, 190, 3
    cell_w = (w - 40) / cols
    parts = []
    for i, (label, value) in enumerate(items):
        x = 20 + (i % cols) * cell_w + cell_w / 2
        y = 70 + (i // cols) * 70
        parts.append(f'<text x="{x:.0f}" y="{y}" class="v">{value}</text>')
        parts.append(f'<text x="{x:.0f}" y="{y + 22}" class="l">{label}</text>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>text{{font-family:{FONT};text-anchor:middle}}.v{{fill:{TEXT};font-size:26px;font-weight:600}}.l{{fill:{MUTED};font-size:13px}}</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{BORDER}"/>
<rect x="20" y="18" width="4" height="16" rx="2" fill="{ACCENT}"/>
<text x="32" y="31" style="text-anchor:start;fill:{TEXT};font-size:14px;font-weight:600">Contributions, public and private</text>
{''.join(parts)}
</svg>"""


def level(count, peak):
    if count == 0:
        return 0
    return min(4, 1 + int(3 * count / max(peak, 1)))


def heatmap_svg(days, today):
    start = today - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    window = {d: v for d, v in days.items() if d >= start}
    peak = sorted(window.values())[int(len(window) * 0.97)] if window else 1
    size, gap, left, top = 12, 3, 36, 28
    weeks = (today - start).days // 7 + 1
    w = left + weeks * (size + gap) + 20
    h = top + 7 * (size + gap) + 34
    cells, months, last_month = [], [], None
    for wk in range(weeks):
        for dow in range(7):
            day = start + dt.timedelta(days=wk * 7 + dow)
            if day > today:
                continue
            x, y = left + wk * (size + gap), top + dow * (size + gap)
            count = window.get(day, 0)
            cells.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" fill="{LEVELS[level(count, peak)]}"><title>{count} on {day:%b %d, %Y}</title></rect>')
            if dow == 0 and day.month != last_month and wk < weeks - 2:
                months.append(f'<text x="{x}" y="{top - 9}">{day:%b}</text>')
                last_month = day.month
    labels = "".join(f'<text x="{left - 8}" y="{top + r * (size + gap) + 10}" style="text-anchor:end">{n}</text>' for r, n in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    lx = w - 20 - 5 * (size + gap) - 70
    ly = h - 22
    legend = f'<text x="{lx - 6}" y="{ly + 10}" style="text-anchor:end">Less</text>'
    legend += "".join(f'<rect x="{lx + i * (size + gap)}" y="{ly}" width="{size}" height="{size}" rx="2" fill="{c}"/>' for i, c in enumerate(LEVELS))
    legend += f'<text x="{lx + 5 * (size + gap) + 4}" y="{ly + 10}">More</text>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>text{{font-family:{FONT};fill:{MUTED};font-size:11px}}</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{BORDER}"/>
{''.join(months)}{labels}{''.join(cells)}{legend}
</svg>"""


def main():
    days, prs, today = fetch()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats.svg"), "w") as f:
        f.write(stats_svg(days, prs, today))
    with open(os.path.join(OUT, "contributions.svg"), "w") as f:
        f.write(heatmap_svg(days, today))


if __name__ == "__main__":
    main()
