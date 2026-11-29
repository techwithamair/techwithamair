
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from html import escape


# ==========================================
# CONFIGURATION
# ==========================================

USERNAME = "techwithamair"
MAX_REPOS = 6
README_PATH = Path("README.md")

START_MARKER = "<!-- REPOS:START -->"
END_MARKER = "<!-- REPOS:END -->"

THEME = (
    "&bg_color=141a2c"
    "&title_color=a5b4fc"
    "&text_color=cbd5e1"
    "&icon_color=a78bfa"
    "&border_color=383558"
    "&border_radius=12"
    "&show_owner=false"
    "&show_icons=true"
)

HEADERS = {
    "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "GitHub-Profile-Updater",
}


# ==========================================
# FETCH GITHUB REPOSITORIES
# ==========================================

def fetch_repositories():
    repositories = []
    page = 1

    while True:
        url = (
            f"https://api.github.com/users/{USERNAME}/repos"
            f"?per_page=100&page={page}&sort=pushed"
        )

        request = Request(url, headers=HEADERS)

        with urlopen(request, timeout=30) as response:
            batch = json.load(response)

        repositories.extend(batch)

        if len(batch) < 100:
            break

        page += 1

    return repositories


# ==========================================
# FILTER AND SORT REPOSITORIES
# ==========================================

def select_repositories(repositories):
    eligible = [
        repo
        for repo in repositories
        if not repo["fork"]
        and not repo["archived"]
        and not repo["private"]
        and not repo["disabled"]
        and repo["name"].lower() != USERNAME.lower()
    ]

    eligible.sort(
        key=lambda repo: (
            repo["pushed_at"] or "",
            repo["stargazers_count"],
        ),
        reverse=True,
    )

    return eligible[:MAX_REPOS]


# ==========================================
# GENERATE REPOSITORY CARDS
# ==========================================

def generate_card(repo):
    name = quote(repo["name"], safe="")
    link = escape(repo["html_url"], quote=True)
    alt = escape(repo["name"], quote=True)

    image = (
        "https://github-readme-stats.vercel.app/api/pin/"
        f"?username={USERNAME}&repo={name}"
        f"{THEME}"
    )

    image = escape(image, quote=True)

    return (
        f'<a href="{link}">\n'
        f'  <img width="48%" '
        f'src="{image}" '
        f'alt="{alt}"/>\n'
        f'</a>'
    )


# ==========================================
# ARRANGE CARDS IN ROWS
# ==========================================

def generate_repository_section(repositories):
    if not repositories:
        return (
            f"{START_MARKER}\n"
            "<p align=\"center\">"
            "New projects coming soon."
            "</p>\n"
            f"{END_MARKER}"
        )

    cards = [
        generate_card(repo)
        for repo in repositories
    ]

    rows = []

    for index in range(0, len(cards), 2):
        row_cards = cards[index:index + 2]

        row = (
            '<p align="center">\n'
            + "\n".join(row_cards)
            + "\n</p>"
        )

        rows.append(row)

    return (
        f"{START_MARKER}\n\n"
        + "\n\n".join(rows)
        + f"\n\n{END_MARKER}"
    )


# ==========================================
# UPDATE README
# ==========================================

def update_readme(repository_section):
    if not README_PATH.exists():
        raise FileNotFoundError(
            "README.md was not found."
        )

    original = README_PATH.read_text(
        encoding="utf-8"
    )

    pattern = (
        re.escape(START_MARKER)
        + r".*?"
        + re.escape(END_MARKER)
    )

    updated, count = re.subn(
        pattern,
        lambda _: repository_section,
        original,
        flags=re.DOTALL,
    )

    if count != 1:
        raise ValueError(
            "Repository markers are missing "
            "or duplicated in README.md."
        )

    if updated == original:
        print("README is already up to date.")
        return

    README_PATH.write_text(
        updated,
        encoding="utf-8",
    )

    print("README updated successfully.")


# ==========================================
# MAIN
# ==========================================

def main():
    print(f"Fetching repositories for {USERNAME}...")

    repositories = fetch_repositories()

    print(
        f"Found {len(repositories)} repositories."
    )

    selected = select_repositories(repositories)

    print(
        f"Selected {len(selected)} repositories."
    )

    for repo in selected:
        print(
            f"  - {repo['name']} | "
            f"Language: {repo['language'] or 'Unknown'} | "
            f"Stars: {repo['stargazers_count']}"
        )

    section = generate_repository_section(selected)

    update_readme(section)

    print("Profile update completed successfully.")


if __name__ == "__main__":
    main()
