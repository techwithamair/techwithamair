
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from html import escape


# ==========================================
# CONFIGURATION
# ==========================================

USERNAME = "techwithamair"
MAX_REPOS = 6
CARDS_PER_ROW = 2

README_PATH = Path("README.md")

START_MARKER = "<!-- REPOS:START -->"
END_MARKER = "<!-- REPOS:END -->"

CARD_API = (
    "https://github-readme-stats.vercel.app/api/pin/"
)

THEME = {
    "bg_color": "141a2c",
    "title_color": "a5b4fc",
    "text_color": "cbd5e1",
    "icon_color": "a78bfa",
    "border_color": "383558",
    "border_radius": "12",
    "show_owner": "false",
}

HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "GitHub-Profile-Updater",
}

token = os.getenv("GH_TOKEN")

if token:
    HEADERS["Authorization"] = f"Bearer {token}"


# ==========================================
# FETCH REPOSITORIES FROM GITHUB
# ==========================================

def fetch_repositories():

    repositories = []
    page = 1

    while True:

        url = (
            f"https://api.github.com/users/{USERNAME}/repos"
            f"?per_page=100&page={page}"
            "&sort=pushed&direction=desc"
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
# GENERATE INDIVIDUAL REPOSITORY CARD
# ==========================================

def generate_card(repo):

    parameters = {
        "username": USERNAME,
        "repo": repo["name"],
        **THEME,
    }

    image_url = (
        CARD_API + "?" + urlencode(parameters)
    )

    link = escape(
        repo["html_url"],
        quote=True,
    )

    image_url = escape(
        image_url,
        quote=True,
    )

    alt_text = escape(
        repo["name"],
        quote=True,
    )

    return (
        f'<a href="{link}">\n'
        f'  <img width="48%" '
        f'src="{image_url}" '
        f'alt="{alt_text}"/>\n'
        f'</a>'
    )


# ==========================================
# ARRANGE CARDS INTO ROWS
# ==========================================

def generate_repository_section(repositories):

    if not repositories:

        return (
            f"{START_MARKER}\n\n"
            '<p align="center">'
            "New projects coming soon."
            "</p>\n\n"
            f"{END_MARKER}"
        )

    cards = [
        generate_card(repo)
        for repo in repositories
    ]

    rows = []

    for index in range(
        0, len(cards), CARDS_PER_ROW
    ):

        row_cards = cards[
            index:index + CARDS_PER_ROW
        ]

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
# UPDATE README SAFELY
# ==========================================

def update_readme(repository_section):

    if not README_PATH.exists():

        raise FileNotFoundError(
            "README.md was not found."
        )

    original = README_PATH.read_text(
        encoding="utf-8"
    )

    if (
        original.count(START_MARKER) != 1
        or original.count(END_MARKER) != 1
    ):

        raise ValueError(
            "Repository section markers are "
            "missing or duplicated."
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
            "Unable to locate repository section."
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
# MAIN PROGRAM
# ==========================================

def main():

    print("=" * 50)
    print("GitHub Profile Repository Updater")
    print("=" * 50)

    print(f"Fetching repositories for {USERNAME}...")

    repositories = fetch_repositories()

    print(
        f"Total repositories found: "
        f"{len(repositories)}"
    )

    selected = select_repositories(repositories)

    print(
        f"Repositories selected: "
        f"{len(selected)}"
    )

    print("\nSelected repositories:\n")

    for repo in selected:

        print(
            f"- {repo['name']} | "
            f"Language: "
            f"{repo['language'] or 'Unknown'} | "
            f"Stars: {repo['stargazers_count']} | "
            f"Forks: {repo['forks_count']}"
        )

    section = generate_repository_section(
        selected
    )

    update_readme(section)

    print("\nProfile update completed successfully.")


if __name__ == "__main__":
    main()
