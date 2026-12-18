"""Generate adaptive, equally sized SVG cards using the GitHub API."""
import json
import os
import textwrap
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

USERNAME = "techwithamair"
MAX_REPOS = 4
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets/profile"
README = ROOT / "README.md"
API = "https://api.github.com"
TOKEN = os.getenv("GH_READ_TOKEN") or os.getenv("GH_TOKEN")

THEMES = {
    "light": dict(bg="#FAFAF9", border="#D6DBD9", text="#172920",
                  muted="#52645C", green="#087F5B", gold="#B7791F",
                  track="#E4E9E6"),
    "dark": dict(bg="#161B22", border="#30363D", text="#E6EDF3",
                 muted="#AAB3BF", green="#6EE7B7", gold="#FBBF24",
                 track="#30363D"),
}
LANG_COLORS = {
    "Python": "#3572A5", "Java": "#B07219", "HTML": "#E34C26",
    "Shell": "#89E051", "JavaScript": "#F1E05A", "TypeScript": "#3178C6",
    "CSS": "#563D7C", "C": "#555555", "C++": "#F34B7D",
    "Rust": "#DEA584", "Go": "#00ADD8", "Other": "#94A3B8",
}

def request_json(path, payload=None):
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "GitHub-Profile-Updater"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    req = Request(API + path, data=data, headers=headers)
    with urlopen(req, timeout=30) as response:
        return json.load(response)

def github_profile():
    if not TOKEN:
        raise RuntimeError("GitHub authentication is required.")
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        pinnedItems(first: 6, types: [REPOSITORY]) {
          nodes {
            ... on Repository {
              name nameWithOwner url description isPrivate isDisabled
              stargazerCount forkCount
              primaryLanguage { name color }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          totalRepositoriesWithContributedCommits
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    response = request_json("/graphql", {
        "query": query, "variables": {"login": USERNAME}
    })
    if response.get("errors"):
        raise RuntimeError(f"GraphQL error: {response['errors']}")
    user = response.get("data", {}).get("user")
    if not user:
        raise RuntimeError("GitHub user not found.")
    return user

def public_repositories():
    repos = []
    for page in range(1, 10001):
        batch = request_json(
            f"/users/{USERNAME}/repos?type=owner&sort=pushed"
            f"&direction=desc&per_page=100&page={page}"
        )
        repos.extend(r for r in batch if not r["private"])
        if len(batch) < 100:
            return repos
    raise RuntimeError("Repository pagination limit reached.")

def choose_projects(user, repos):
    selected, seen = [], set()

    def add(repo):
        key = repo["full_name"].lower()
        if key not in seen and len(selected) < MAX_REPOS:
            seen.add(key)
            selected.append(repo)

    for node in user["pinnedItems"]["nodes"]:
        if not node or node["isPrivate"] or node["isDisabled"]:
            continue
        if node["nameWithOwner"].lower() == f"{USERNAME}/{USERNAME}".lower():
            continue
        lang = node["primaryLanguage"] or {}
        add(dict(name=node["name"], full_name=node["nameWithOwner"],
                 url=node["url"], description=node["description"],
                 language=lang.get("name"), color=lang.get("color"),
                 stars=node["stargazerCount"], forks=node["forkCount"],
                 pinned=True))

    eligible = [r for r in repos if not (
        r["fork"] or r["archived"] or r["disabled"]
        or r["name"].lower() == USERNAME.lower())]
    # A personal website is a fallback, unless deliberately pinned.
    eligible.sort(key=lambda r: (not r["name"].lower().endswith(".github.io"),
                                  r["pushed_at"] or "",
                                  r["stargazers_count"]), reverse=True)
    for repo in eligible:
        add(dict(name=repo["name"], full_name=repo["full_name"],
                 url=repo["html_url"], description=repo["description"],
                 language=repo["language"], color=None,
                 stars=repo["stargazers_count"], forks=repo["forks_count"],
                 pinned=False))
    return selected

def language_bytes(repos):
    counts = Counter()
    for repo in repos:
        if repo["fork"] or repo["name"].lower() == USERNAME.lower():
            continue
        path = quote(repo["full_name"], safe="/")
        counts.update(request_json(f"/repos/{path}/languages"))
    return counts

def streaks(calendar):
    days = sorted((date.fromisoformat(day["date"]), day["contributionCount"])
                  for week in calendar["weeks"]
                  for day in week["contributionDays"])
    run = longest = 0
    previous = None
    for day, count in days:
        if count:
            run = run + 1 if previous == day - timedelta(days=1) else 1
            longest = max(longest, run)
        else:
            run = 0
        previous = day
    # An inactive latest day can still be in progress.
    active = {day: count for day, count in days}
    latest = days[-1][0] if days else None
    current = 0
    if latest is not None:
        if not active[latest]:
            latest -= timedelta(days=1)
        while active.get(latest, 0):
            current += 1
            latest -= timedelta(days=1)
    return current, longest

def esc(value):
    return escape(str(value), quote=True)

def short(value, width):
    value = " ".join(str(value).split())
    return value if len(value) <= width else value[:width-1] + "…"

def text(x, y, value, color, size=15, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{esc(value)}</text>')

def svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" role="img">'
            f'<title>{esc(title)}</title>'
            f'<g font-family="Arial,Helvetica,sans-serif">{body}</g></svg>\n')

def write_svg(name, content):
    (ASSETS / name).write_text(content, encoding="utf-8")

def panel(w, h, p):
    return (f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" '
            f'fill="{p["bg"]}" stroke="{p["border"]}"/>')

def header():
    background = ('<defs><linearGradient id="g"><stop stop-color="#064E3B"/>'
                  '<stop offset="1" stop-color="#0D9488"/></linearGradient></defs>'
                  '<rect width="820" height="108" rx="12" fill="url(#g)"/>')
    lines = "".join(f'<circle cx="760" cy="54" r="{r}" fill="none" '
                    'stroke="#FFFFFF" stroke-opacity=".1"/>'
                    for r in (22, 37, 52, 67, 82))
    body = (background + lines
            + text(26, 45, "Shaik Amair Ahmed", "#FFFFFF", 30, 700)
            + text(26, 75, "Software Engineering · Computer Science · Cybersecurity",
                   "#D1FAE5", 16))
    return svg(820, 108, body, "Shaik Amair Ahmed")

def button(label, color):
    body = f'<rect width="105" height="30" rx="6" fill="{color}"/>'
    body += text(52.5, 20, label, "#FFFFFF", 13, 700, "middle")
    return svg(105, 30, body, label)

def repo_card(repo, p):
    w, h = 400, 136
    accent = p["green"] if repo["pinned"] else p["border"]
    body = panel(w, h, p)
    body += f'<rect x="14" y="1" width="372" height="4" rx="2" fill="{accent}"/>'
    name = (repo["name"] if repo["full_name"].split("/")[0].lower() == USERNAME.lower()
            else repo["full_name"])
    body += text(17, 33, short(name, 26 if repo["pinned"] else 33),
                 p["green"], 18, 700)
    if repo["pinned"]:
        body += text(382, 32, "PINNED", p["gold"], 10, 700, "end")
    desc = " ".join((repo["description"] or "No description provided.").split())
    lines = textwrap.wrap(desc, width=44, max_lines=2, placeholder="…")
    for i, line in enumerate(lines):
        body += text(17, 59 + i * 19, line, p["muted"], 13)
    language = repo["language"] or "No language"
    color = repo["color"] or LANG_COLORS.get(language, "#94A3B8")
    # GraphQL returns a hex color; guard attributes against malformed input.
    if not (len(color) == 7 and color[0] == "#" and
            all(c in "0123456789abcdefABCDEF" for c in color[1:])):
        color = "#94A3B8"
    body += f'<circle cx="23" cy="111" r="5" fill="{color}"/>'
    body += text(35, 115, short(language, 20), p["muted"], 12)
    body += text(255, 115, f'Stars {repo["stars"]:,}', p["gold"], 12)
    body += text(382, 115, f'Forks {repo["forks"]:,}', p["muted"], 12, anchor="end")
    return svg(w, h, body, name + " — " + desc)

def analytics(user, repos, languages, p):
    c = user["contributionsCollection"]
    calendar = c["contributionCalendar"]
    current, longest = streaks(calendar)
    metrics = [
        ("Total stars", sum(r["stargazers_count"] for r in repos)),
        ("Commits · 1y", c["totalCommitContributions"]),
        ("Pull requests · 1y", c["totalPullRequestContributions"]),
        ("Issues · 1y", c["totalIssueContributions"]),
        ("Public repos", len(repos)),
        ("Repos committed to · 1y", c["totalRepositoriesWithContributedCommits"]),
        ("Followers", user["followers"]["totalCount"]),
        ("Contributions · 1y", calendar["totalContributions"]),
    ]
    body = panel(820, 322, p)
    for i, (label, value) in enumerate(metrics):
        x, y = 103 + (i % 4) * 204, 32 + (i // 4) * 57
        body += text(x, y, f"{value:,}", p["green"], 23, 700, "middle")
        body += text(x, y+19, label, p["muted"], 12, anchor="middle")
    for y in (123, 195):
        body += f'<path d="M20 {y} H800" stroke="{p["border"]}"/>'
    for x, label, value in [(205, "Current streak · days", current),
                            (615, "Longest streak · days", longest)]:
        body += text(x, 155, f"{value:,}", p["gold"], 24, 700, "middle")
        body += text(x, 175, label, p["muted"], 12, anchor="middle")
    body += text(20, 216, "Languages · public non-fork repo bytes", p["text"], 13, 700)
    total = sum(languages.values())
    if total:
        entries = languages.most_common(4)
        rest = total - sum(n for _, n in entries)
        if rest:
            entries.append(("Other", rest))
        palette = ["#3572A5", "#B07219", "#0D9488", "#8B5CF6", "#64748B"]
        colors = [LANG_COLORS.get(lang, palette[i]) for i,(lang,_) in enumerate(entries)]
        # Donut segments, in the same order as the legend.
        import math
        circumference = 2 * math.pi * 39
        offset = 0
        for i, ((lang, value), color) in enumerate(zip(entries, colors)):
            length = circumference * value / total
            body += (f'<circle cx="70" cy="269" r="39" fill="none" stroke="{color}" '
                     f'stroke-width="13" stroke-dasharray="{length:.4f} {circumference:.4f}" '
                     f'stroke-dashoffset="{-offset:.4f}" transform="rotate(-90 70 269)"/>')
            offset += length
            x, y = 145 + (i % 3) * 220, 251 + (i // 3) * 28
            body += f'<circle cx="{x}" cy="{y-4}" r="5" fill="{color}"/>'
            body += text(x+12, y, f"{short(lang, 17)} {value/total:.1%}", p["muted"], 12)
        body += text(70, 273, len(languages), p["text"], 21, 700, "middle")
    else:
        body += text(20, 254, "No language data available.", p["muted"], 14)
    return svg(820, 322, body, "GitHub analytics — trailing-year activity and language breakdown")

def picture(stem, alt, width):
    base = f"assets/profile/{stem}"
    return (f'<picture><source media="(prefers-color-scheme: dark)" '
            f'srcset="{base}-dark.svg"/>'
            f'<source media="(prefers-color-scheme: light)" srcset="{base}-light.svg"/>'
            f'<img width="{width}" src="{base}-light.svg" alt="{esc(alt)}"/></picture>')

def replace_section(source, name, content):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError(f"Missing or duplicate {name} markers.")
    a, b = source.index(start), source.index(end)
    if a > b:
        raise ValueError(f"Invalid {name} marker order.")
    return source[:a] + start + "\n\n" + content + "\n\n" + source[b:]

def generate(user, repos, languages):
    selected = choose_projects(user, repos)
    # Validate the template before changing output files.
    source = README.read_text(encoding="utf-8")
    links = []
    for index, repo in enumerate(selected, 1):
        image = picture(f"repo-{index}", repo["full_name"], "48%")
        links.append(f'<a href="{esc(repo["url"])}">{image}</a>')
        print(("PINNED " if repo["pinned"] else "RECENT ") + repo["full_name"])
    rows = ['<p align="center">' + " ".join(links[i:i+2]) + '</p>'
            for i in range(0, len(links), 2)]
    source = replace_section(source, "REPOS", "\n\n".join(rows) or "No public projects yet.")
    source = replace_section(source, "ANALYTICS",
        '<p align="center">' + picture("analytics", "GitHub statistics and language breakdown", "100%") + '</p>'
        + "\n\n<sub>Activity and streaks use the trailing-year GitHub calendar; counts reflect data visible to the workflow token.</sub>")
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_svg("header.svg", header())
    write_svg("portfolio.svg", button("Portfolio", "#087F5B"))
    write_svg("linkedin.svg", button("LinkedIn", "#334155"))
    for mode, theme in THEMES.items():
        for index, repo in enumerate(selected, 1):
            write_svg(f"repo-{index}-{mode}.svg", repo_card(repo, theme))
        write_svg(f"analytics-{mode}.svg", analytics(user, repos, languages, theme))
    # Remove only obsolete numbered card assets generated by this script.
    for index in range(len(selected)+1, MAX_REPOS+1):
        for mode in THEMES:
            (ASSETS / f"repo-{index}-{mode}.svg").unlink(missing_ok=True)
    if README.read_text(encoding="utf-8") != source:
        README.write_text(source, encoding="utf-8")
    print("Profile generated successfully.")

def main():
    user = github_profile()
    repos = public_repositories()
    generate(user, repos, language_bytes(repos))

if __name__ == "__main__":
    main()
