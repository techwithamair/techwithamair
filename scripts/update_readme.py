
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from html import escape

USERNAME = "techwithamair"
MAX_REPOS = 6

headers = {
    "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
    "Accept": "application/vnd.github+json",
}

repositories = []
page = 1

while True:
    url = (
        f"https://api.github.com/users/{USERNAME}/repos"
        f"?per_page=100&page={page}&sort=pushed"
    )

    request = Request(url, headers=headers)

    with urlopen(request, timeout=30) as response:
        batch = json.load(response)

    repositories.extend(batch)

    if len(batch) < 100:
        break

    page += 1

repositories = [
    repo for repo in repositories
    if not repo["fork"]
    and not repo["archived"]
    and not repo["private"]
    and not repo["disabled"]
    and repo["name"].lower() != USERNAME.lower()
]

repositories.sort(
    key=lambda repo: (
        repo["pushed_at"] or "",
        repo["stargazers_count"]
    ),
    reverse=True,
)

cards = []

for repo in repositories[:MAX_REPOS]:
    name = quote(repo["name"], safe="")
    link = escape(repo["html_url"], quote=True)

    image = (
        "https://github-readme-stats.vercel.app/api/pin/"
        f"?username={USERNAME}&repo={name}"
        "&theme=github_dark&hide_border=true"
    )

    cards.append(
        f'<a href="{link}">\n'
        f'  <img width="48%" src="{escape(image, quote=True)}" '
        f'alt="{escape(repo["name"], quote=True)}"/>\n'
        '</a>'
    )

rows = [
    '<p align="center">\n'
    + "\n".join(cards[i:i + 2])
    + "\n</p>"
    for i in range(0, len(cards), 2)
]

content = (
    "<!-- REPOS:START -->\n"
    + "\n".join(rows)
    + "\n<!-- REPOS:END -->"
)

path = Path("README.md")
readme = path.read_text(encoding="utf-8")

pattern = r"<!-- REPOS:START -->.*?<!-- REPOS:END -->"

updated, count = re.subn(
    pattern,
    lambda _: content,
    readme,
    flags=re.DOTALL,
)

if count != 1:
    raise ValueError("Repository section markers missing or duplicated.")

path.write_text(updated, encoding="utf-8")

print("Repository cards updated successfully.")
