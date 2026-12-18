
import json
import os

from pathlib import Path
from html import escape
from urllib.request import Request, urlopen
from urllib.parse import urlencode


# ==========================================
# CONFIGURATION
# ==========================================

USERNAME = "techwithamair"

MAX_REPOS = 4
CARDS_PER_ROW = 2

ROOT = Path(__file__).resolve().parents[1]
README_PATH = ROOT / "README.md"

START_MARKER = "<!-- REPOS:START -->"
END_MARKER = "<!-- REPOS:END -->"

REST_API = "https://api.github.com"
GRAPHQL_API = "https://api.github.com/graphql"

CARD_API = (
    "https://github-readme-stats.vercel.app/api/pin/"
)

TOKEN = (
    os.getenv("GH_READ_TOKEN")
    or os.getenv("GH_TOKEN")
)

HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "GitHub-Profile-Updater",
    "X-GitHub-Api-Version": "2022-11-28",
}

if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


# ==========================================
# API REQUEST HELPER
# ==========================================

def request_json(url, payload=None):

    headers = HEADERS.copy()
    data = None

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(
        url,
        data=data,
        headers=headers,
    )

    with urlopen(request, timeout=30) as response:
        return json.load(response)


# ==========================================
# FETCH PINNED REPOSITORIES
# ==========================================

def fetch_pinned_repositories():

    if not TOKEN:
        raise RuntimeError(
            "GitHub authentication is required."
        )

    query = """
    query PinnedRepositories($login: String!) {
      user(login: $login) {
        pinnedItems(first: 6, types: [REPOSITORY]) {
          nodes {
            ... on Repository {
              name
              nameWithOwner
              url
              isPrivate
              isDisabled
              owner {
                login
              }
            }
          }
        }
      }
    }
    """

    result = request_json(
        GRAPHQL_API,
        {
            "query": query,
            "variables": {
                "login": USERNAME,
            },
        },
    )

    if result.get("errors"):
        raise RuntimeError(
            f"GraphQL error: {result['errors']}"
        )

    user = result.get("data", {}).get("user")

    if not user:
        raise RuntimeError("GitHub user not found.")

    nodes = user["pinnedItems"]["nodes"]

    repositories = []

    for repo in nodes:

        if not repo:
            continue

        if repo["isPrivate"] or repo["isDisabled"]:
            continue

        if (
            repo["nameWithOwner"].lower()
            == f"{USERNAME}/{USERNAME}".lower()
        ):
            continue

        repositories.append({
            "name": repo["name"],
            "full_name": repo["nameWithOwner"],
            "owner": repo["owner"]["login"],
            "html_url": repo["url"],
            "pinned": True,
        })

    return repositories


# ==========================================
# FETCH RECENT PUBLIC REPOSITORIES
# ==========================================

def fetch_recent_repositories():

    repositories = []
    page = 1

    while True:

        parameters = urlencode({
            "per_page": 100,
            "page": page,
            "sort": "pushed",
            "direction": "desc",
            "type": "owner",
        })

        url = (
            f"{REST_API}/users/{USERNAME}/repos"
            f"?{parameters}"
        )

        batch = request_json(url)

        for repo in batch:

            if (
                repo["private"]
                or repo["fork"]
                or repo["archived"]
                or repo["disabled"]
                or repo["name"].lower()
                == USERNAME.lower()
            ):
                continue

            repositories.append({
                "name": repo["name"],
                "full_name": repo["full_name"],
                "owner": repo["owner"]["login"],
                "html_url": repo["html_url"],
                "pushed_at": repo["pushed_at"],
                "stargazers_count": (
                    repo["stargazers_count"]
                ),
                "pinned": False,
            })

        if len(batch) < 100:
            break

        page += 1

    repositories.sort(
        key=lambda repo: (
            repo["pushed_at"] or "",
            repo["stargazers_count"],
        ),
        reverse=True,
    )

    return repositories


# ==========================================
# SELECT PINNED PROJECTS FIRST
# ==========================================

def select_repositories(pinned, recent):

    selected = []
    seen = set()

    for repo in pinned + recent:

        identifier = repo["full_name"].lower()

        if identifier in seen:
            continue

        selected.append(repo)
        seen.add(identifier)

        if len(selected) >= MAX_REPOS:
            break

    return selected


# ==========================================
# GENERATE THEME-SPECIFIC CARD URL
# ==========================================

def card_url(repo, theme):

    parameters = {
        "username": repo["owner"],
        "repo": repo["name"],
        "theme": theme,
        "border_radius": 8,
        "show_owner": (
            "true"
            if repo["owner"].lower() != USERNAME.lower()
            else "false"
        ),
    }

    url = CARD_API + "?" + urlencode(parameters)

    return escape(url, quote=True)


# ==========================================
# GENERATE ADAPTIVE REPOSITORY CARD
# ==========================================

def generate_card(repo):

    light_url = card_url(repo, "default")
    dark_url = card_url(repo, "github_dark")

    link = escape(
        repo["html_url"],
        quote=True,
    )

    name = escape(
        repo["full_name"],
        quote=True,
    )

    return (
        f'<a href="{link}">\n'
        '  <picture>\n'
        '    <source '
        'media="(prefers-color-scheme: dark)" '
        f'srcset="{dark_url}"/>\n'
        '    <source '
        'media="(prefers-color-scheme: light)" '
        f'srcset="{light_url}"/>\n'
        f'    <img width="49%" src="{light_url}" '
        f'alt="{name}"/>\n'
        '  </picture>\n'
        '</a>'
    )


# ==========================================
# GENERATE REPOSITORY SECTION
# ==========================================

def generate_repository_section(repositories):

    sections = [START_MARKER]

    if not repositories:

        sections.append(
            "New projects coming soon."
        )

    else:

        cards = [
            generate_card(repo)
            for repo in repositories
        ]

        for index in range(
            0,
            len(cards),
            CARDS_PER_ROW,
        ):

            row_cards = cards[
                index:index + CARDS_PER_ROW
            ]

            sections.append(
                '<p align="center">\n'
                + "\n".join(row_cards)
                + "\n</p>"
            )

    sections.append(END_MARKER)

    return "\n\n".join(sections)


# ==========================================
# UPDATE README SAFELY
# ==========================================

def update_readme(section):

    original = README_PATH.read_text(
        encoding="utf-8"
    )

    if (
        original.count(START_MARKER) != 1
        or original.count(END_MARKER) != 1
    ):
        raise ValueError(
            "Repository markers are missing "
            "or duplicated."
        )

    start = original.index(START_MARKER)
    end = original.index(END_MARKER)

    if end < start:
        raise ValueError(
            "Repository markers are in the wrong order."
        )

    end += len(END_MARKER)

    updated = (
        original[:start]
        + section
        + original[end:]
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

    print("Fetching pinned repositories...")

    pinned = fetch_pinned_repositories()

    print(f"Pinned repositories: {len(pinned)}")

    print("Fetching recent repositories...")

    recent = fetch_recent_repositories()

    selected = select_repositories(
        pinned,
        recent,
    )

    print("\nSelected repositories:")

    for index, repo in enumerate(selected, 1):

        priority = (
            "PINNED"
            if repo["pinned"]
            else "RECENT"
        )

        print(
            f"{index}. [{priority}] "
            f"{repo['full_name']}"
        )

    section = generate_repository_section(
        selected
    )

    update_readme(section)

    print("Profile update completed.")


if __name__ == "__main__":
    main()
