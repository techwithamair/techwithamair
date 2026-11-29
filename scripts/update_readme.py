
import json
import os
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

ROOT = Path(__file__).resolve().parents[1]
README_PATH = ROOT / "README.md"

START_MARKER = "<!-- REPOS:START -->"
END_MARKER = "<!-- REPOS:END -->"

GRAPHQL_API = "https://api.github.com/graphql"
REST_API = "https://api.github.com"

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
# FETCH ACTUAL PINNED REPOSITORIES
# ==========================================

def fetch_pinned_repositories():

    if not TOKEN:
        raise RuntimeError(
            "GitHub token required to fetch pinned repositories."
        )

    query = """
    query GetPinnedRepositories($login: String!) {
      user(login: $login) {
        pinnedItems(first: 6, types: [REPOSITORY]) {
          nodes {
            ... on Repository {
              name
              nameWithOwner
              url
              description
              isPrivate
              isArchived
              isDisabled
              isFork
              pushedAt
              stargazerCount
              forkCount
              owner {
                login
              }
              primaryLanguage {
                name
              }
            }
          }
        }
      }
    }
    """

    payload = {
        "query": query,
        "variables": {
            "login": USERNAME,
        },
    }

    result = request_json(
        GRAPHQL_API,
        payload,
    )

    if result.get("errors"):
        raise RuntimeError(
            f"Unable to retrieve pinned repositories: "
            f"{result['errors']}"
        )

    user = result.get("data", {}).get("user")

    if not user:
        raise RuntimeError(
            "GitHub user was not found."
        )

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
            "description": repo["description"],
            "language": (
                repo["primaryLanguage"]["name"]
                if repo["primaryLanguage"]
                else None
            ),
            "stargazers_count": repo["stargazerCount"],
            "forks_count": repo["forkCount"],
            "pushed_at": repo["pushedAt"],
            "pinned": True,
        })

    return repositories


# ==========================================
# FETCH ALL PUBLIC OWNED REPOSITORIES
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
                "description": repo["description"],
                "language": repo["language"],
                "stargazers_count": repo["stargazers_count"],
                "forks_count": repo["forks_count"],
                "pushed_at": repo["pushed_at"],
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
# PRIORITY SELECTION
# ==========================================

def select_repositories(pinned, recent):

    selected = []
    seen = set()

    # First priority: actual GitHub pins.
    # Second priority: recent push activity.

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
# GENERATE REPOSITORY CARD
# ==========================================

def generate_card(repo):

    parameters = {
        "username": repo["owner"],
        "repo": repo["name"],
        **THEME,
    }

    # Highlight pinned projects with
    # a brighter purple border.

    if repo["pinned"]:
        parameters["border_color"] = "a78bfa"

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

def generate_rows(repositories):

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

        rows.append(
            '<p align="center">\n'
            + "\n".join(row_cards)
            + "\n</p>"
        )

    return "\n\n".join(rows)


# ==========================================
# GENERATE COMPLETE REPOSITORY SECTION
# ==========================================

def generate_repository_section(repositories):

    pinned = [
        repo for repo in repositories
        if repo["pinned"]
    ]

    recent = [
        repo for repo in repositories
        if not repo["pinned"]
    ]

    sections = [START_MARKER]

    if pinned:

        sections.append(
            "### 📌 Featured Projects"
        )

        sections.append(
            generate_rows(pinned)
        )

    if recent:

        sections.append(
            "### Recently Active Repositories"
        )

        sections.append(
            generate_rows(recent)
        )

    if not repositories:

        sections.append(
            '<p align="center">'
            "New projects coming soon."
            "</p>"
        )

    sections.append(END_MARKER)

    return "\n\n".join(sections)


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
            "README repository markers are "
            "missing or duplicated."
        )

    start = original.index(START_MARKER)
    end = original.index(END_MARKER)

    if end < start:
        raise ValueError(
            "README markers are in the wrong order."
        )

    end += len(END_MARKER)

    updated = (
        original[:start]
        + repository_section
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

    print("=" * 60)
    print("GitHub Profile Repository Updater")
    print("=" * 60)

    print("\nFetching pinned repositories...")

    pinned = fetch_pinned_repositories()

    print(
        f"Pinned repositories found: {len(pinned)}"
    )

    print("\nFetching recently active repositories...")

    recent = fetch_recent_repositories()

    print(
        f"Eligible repositories found: {len(recent)}"
    )

    selected = select_repositories(
        pinned,
        recent,
    )

    print("\nSelected repository order:\n")

    for index, repo in enumerate(selected, 1):

        priority = (
            "PINNED"
            if repo["pinned"]
            else "RECENT"
        )

        print(
            f"{index}. [{priority}] "
            f"{repo['full_name']} | "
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
