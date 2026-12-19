"""Generate adaptive, equally sized SVG cards using the GitHub API."""
import json
import ast
import base64
import tomllib
import os
import re
import textwrap
from calendar import monthrange
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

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
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount contributionLevel } }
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

    return selected

# Add only technologies you personally confirm here (e.g. "Linux").
# Automatic detections below describe repository evidence, not proficiency.
MANUAL_SKILLS = ()

SKILL_CATEGORIES = (
    "Programming Languages", "Backend Engineering", "Databases & Persistence",
    "APIs & Integrations", "Testing & Code Quality",
    "Infrastructure & Deployment", "CI/CD & Version Control",
    "Dependency & Environment Management", "Data & Configuration Formats",
    "Systems & Developer Tools",
)
MOBILE_GROUPS = (
    ("Programming Languages", (0,)),
    ("Backend Engineering & APIs", (1, 3)),
    ("Databases & Persistence", (2,)),
    ("DevOps & Systems", (5, 6, 9)),
    ("Development & Quality Tools", (4, 7, 8)),
)
# Map exact package/import names to technology labels. No frontend stack.
PACKAGE_GROUPS = {
    1: {"fastapi": "FastAPI", "django": "Django", "flask": "Flask", "starlette": "Starlette",
        "litestar": "Litestar", "sanic": "Sanic", "falcon": "Falcon",
        "uvicorn": "Uvicorn", "gunicorn": "Gunicorn", "hypercorn": "Hypercorn",
        "celery": "Celery", "dramatiq": "Dramatiq", "rq": "RQ",
        "pydantic": "Pydantic", "pydantic-settings": "Pydantic",
        "streamlit": "Streamlit", "gradio": "Gradio", "spring-boot": "Spring Boot",
        "spring-boot-starter-web": "Spring Boot", "quarkus": "Quarkus",
        "express": "Express", "nestjs": "NestJS", "fastify": "Fastify",
        "pandas": "pandas", "numpy": "NumPy", "polars": "Polars",
        "scikit-learn": "scikit-learn", "torch": "PyTorch",
        "tensorflow": "TensorFlow", "transformers": "Transformers"},
    2: {"sqlalchemy": "SQLAlchemy", "alembic": "Alembic", "sqlmodel": "SQLModel",
        "psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "psycopg2-binary": "PostgreSQL",
        "asyncpg": "PostgreSQL", "postgresql": "PostgreSQL",
        "sqlite3": "SQLite", "aiosqlite": "SQLite", "mysqlclient": "MySQL",
        "pymysql": "MySQL", "mysql-connector-python": "MySQL", "mysql-connector": "MySQL",
        "pymongo": "MongoDB", "motor": "MongoDB", "redis": "Redis",
        "duckdb": "DuckDB", "elasticsearch": "Elasticsearch",
        "pgvector": "pgvector", "chromadb": "Chroma", "qdrant-client": "Qdrant",
        "hibernate-core": "Hibernate", "prisma": "Prisma"},
    3: {"requests": "Requests", "urllib": "urllib", "httpx": "HTTPX", "aiohttp": "aiohttp",
        "openai": "OpenAI SDK", "anthropic": "Anthropic SDK", "groq": "Groq SDK",
        "google-genai": "Google GenAI", "mcp": "MCP", "fastmcp": "MCP",
        "grpcio": "gRPC", "grpc": "gRPC", "strawberry-graphql": "GraphQL",
        "strawberry": "GraphQL", "graphene": "GraphQL", "ariadne": "GraphQL",
        "gql": "GraphQL", "langchain": "LangChain", "langgraph": "LangGraph",
        "llama-index": "LlamaIndex", "boto3": "AWS SDK", "pygithub": "PyGithub",
        "websockets": "WebSockets", "python-socketio": "Socket.IO",
        "kafka-python": "Kafka", "confluent-kafka": "Kafka", "pika": "RabbitMQ"},
    4: {"pytest": "Pytest", "unittest": "unittest", "hypothesis": "Hypothesis",
        "ruff": "Ruff", "black": "Black", "mypy": "mypy", "pyright": "Pyright",
        "pylint": "Pylint", "flake8": "Flake8", "isort": "isort",
        "coverage": "Coverage.py", "pytest-cov": "Coverage.py",
        "tox": "tox", "nox": "nox", "pre-commit": "pre-commit",
        "bandit": "Bandit", "safety": "Safety", "pip-audit": "pip-audit",
        "junit": "JUnit", "junit-jupiter": "JUnit", "mockito-core": "Mockito",
        "testcontainers": "Testcontainers", "playwright": "Playwright",
        "selenium": "Selenium"},
    5: {"kubernetes": "Kubernetes", "docker": "Docker SDK",
        "aws-cdk-lib": "AWS CDK", "pulumi": "Pulumi", "ansible": "Ansible"},
    7: {"pip": "pip", "pipenv": "Pipenv", "poetry": "Poetry", "uv": "uv",
        "virtualenv": "virtualenv", "venv": "venv", "hatch": "Hatch",
        "pdm": "PDM", "setuptools": "setuptools"},
    8: {"pyyaml": "YAML", "yaml": "YAML", "tomli": "TOML", "tomllib": "TOML",
        "json": "JSON", "csv": "CSV", "xml": "XML", "python-dotenv": "dotenv",
        "dotenv": "dotenv"},
    9: {"logging": "Python logging", "loguru": "Loguru", "structlog": "structlog",
        "prometheus-client": "Prometheus", "opentelemetry-api": "OpenTelemetry",
        "opentelemetry-sdk": "OpenTelemetry", "sentry-sdk": "Sentry",
        "click": "Click", "typer": "Typer", "argparse": "argparse",
        "rich": "Rich", "psutil": "psutil"},
}
LANGUAGE_NAMES = frozenset({
    "Python", "Java", "C", "C++", "C#", "Go", "Rust", "Kotlin", "Scala",
    "Ruby", "PHP", "Swift", "Dart", "R", "Julia", "Haskell", "Elixir",
    "Erlang", "Lua", "Perl", "Zig", "Assembly", "Objective-C", "Clojure",
    "F#", "OCaml", "MATLAB", "Fortran", "COBOL", "Groovy", "Crystal",
    "Nim", "Solidity", "V", "Ada", "D", "Prolog", "Scheme", "Common Lisp",
})
IGNORED_DIRS = frozenset({"node_modules", "vendor", "vendors", "dist", "build",
    ".venv", "venv", "__pycache__", ".git", ".idea", ".pytest_cache",
    "third_party", "third-party", "external", "generated", "site-packages"})

def add_package(groups, name):
    name = re.sub(r"[-_.]+", "-", str(name).lower().strip())
    for i, mapping in PACKAGE_GROUPS.items():
        if name in mapping:
            groups[i].add(mapping[name])

def dependency_name(spec):
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", str(spec))
    return match.group(1) if match else ""

def file_evidence(groups, path):
    """Filename evidence only for format/tool-specific files; no generic YAML inference."""
    path = path.lower()
    name = path.rsplit("/", 1)[-1]
    suffix = Path(name).suffix
    formats = {".yaml": "YAML", ".yml": "YAML", ".toml": "TOML",
               ".json": "JSON", ".csv": "CSV", ".xml": "XML",
               ".ini": "INI", ".jsonl": "JSONL", ".parquet": "Parquet"}
    if suffix in formats:
        groups[8].add(formats[suffix])
    if suffix == ".sql":
        groups[2].add("SQL")
    if suffix in {".sqlite", ".sqlite3"}:
        groups[2].add("SQLite")
    if suffix in {".sh", ".bash"}:
        groups[9].add("Shell")
    if suffix == ".bash" or name in {".bashrc", ".bash_profile"}:
        groups[9].add("Bash")
    if suffix == ".ps1":
        groups[9].add("PowerShell")
    if name in {"dockerfile", "containerfile"} or name.startswith("dockerfile.") or name in {
        "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
        groups[5].add("Docker")
    if suffix == ".tf":
        groups[5].add("Terraform")
    if name == "chart.yaml":
        groups[5].add("Helm")
    if name == "nginx.conf" or path.startswith("nginx/"):
        groups[5].add("Nginx")
    if name in {"ansible.cfg", "ansible.yml", "ansible.yaml"}:
        groups[5].add("Ansible")
    if path.startswith(".github/workflows/") and suffix in {".yml", ".yaml"}:
        groups[6].add("GitHub Actions")
    for n, tech in {".gitlab-ci.yml": "GitLab CI", "jenkinsfile": "Jenkins",
                    "azure-pipelines.yml": "Azure Pipelines", ".travis.yml": "Travis CI"}.items():
        if name == n: groups[6].add(tech)
    if path.startswith(".circleci/") and name == "config.yml":
        groups[6].add("CircleCI")
    for names, i, tech in [
        ({"uv.lock"}, 7, "uv"), ({"pipfile", "pipfile.lock"}, 7, "Pipenv"),
        ({"poetry.lock"}, 7, "Poetry"), ({"pdm.lock"}, 7, "PDM"),
        ({"pom.xml", "mvnw"}, 7, "Maven"),
        ({"build.gradle", "build.gradle.kts", "gradlew"}, 7, "Gradle"),
        ({"requirements.txt"}, 7, "pip"),
        ({"package-lock.json"}, 7, "npm"), ({"pnpm-lock.yaml"}, 7, "pnpm"),
        ({"yarn.lock"}, 7, "Yarn"), ({"cargo.toml", "cargo.lock"}, 7, "Cargo"),
        ({"go.mod"}, 7, "Go modules"),
        ({"ruff.toml", ".ruff.toml"}, 4, "Ruff"), ({"pytest.ini"}, 4, "Pytest"),
        ({"mypy.ini", ".mypy.ini"}, 4, "mypy"), ({"pyrightconfig.json"}, 4, "Pyright"),
        ({".flake8"}, 4, "Flake8"), ({".pylintrc"}, 4, "Pylint"),
        ({"tox.ini"}, 4, "tox"), ({"noxfile.py"}, 4, "nox"),
        ({".pre-commit-config.yaml"}, 4, "pre-commit"),
        ({".coveragerc"}, 4, "Coverage.py"), ({"manage.py"}, 1, "Django"),
        ({"makefile", "gnumakefile"}, 9, "Make"), ({"cmakelists.txt"}, 9, "CMake"),
        ({"openapi.yaml", "openapi.yml", "openapi.json", "swagger.yaml", "swagger.json"}, 3, "OpenAPI"),
    ]:
        if name in names: groups[i].add(tech)
    if name.endswith(".postman_collection.json"):
        groups[3].add("Postman")
    if suffix == ".proto":
        groups[3].add("Protocol Buffers")

def manifest_evidence(groups, path, content):
    name = path.lower().rsplit("/", 1)[-1]
    try:
        if name in {"pyproject.toml", "pipfile"}:
            data = tomllib.loads(content)
            if name == "pyproject.toml":
                project = data.get("project", {})
                specs = list(project.get("dependencies", []))
                for values in project.get("optional-dependencies", {}).values():
                    specs.extend(values)
                for values in data.get("dependency-groups", {}).values():
                    specs.extend(v for v in values if isinstance(v, str))
                for spec in specs:
                    add_package(groups, dependency_name(spec))
                for tool, config in data.get("tool", {}).items():
                    add_package(groups, tool)
                    if tool == "poetry" and isinstance(config, dict):
                        for dep in config.get("dependencies", {}):
                            add_package(groups, dep)
                        for group in config.get("group", {}).values():
                            for dep in group.get("dependencies", {}):
                                add_package(groups, dep)
                for spec in data.get("build-system", {}).get("requires", []):
                    add_package(groups, dependency_name(spec))
            else:
                for section in ("packages", "dev-packages"):
                    for dep in data.get(section, {}): add_package(groups, dep)
        elif name == "package.json":
            data = json.loads(content)
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                for dep in data.get(section, {}): add_package(groups, dep)
        elif name.startswith("requirements") and name.endswith((".txt", ".in")):
            for line in content.splitlines():
                add_package(groups, dependency_name(line))
            groups[7].add("pip")
        elif name == "pom.xml":
            import xml.etree.ElementTree as ET
            root = ET.fromstring(content)
            for dep in root.findall(".//{*}dependency/{*}artifactId"):
                add_package(groups, dep.text or "")
        elif name.endswith(".py"):
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names: add_package(groups, alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    add_package(groups, node.module.split(".")[0])
            if "FastAPI" in groups[1] and any(
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                            and d.func.attr in {"get", "post", "put", "patch", "delete"}
                            for d in node.decorator_list)
                    for node in ast.walk(tree)):
                groups[3].update({"REST", "OpenAPI"})
        elif name.endswith((".sh", ".bash")):
            if re.match(r"^#![^\n]*\bbash\b", content):
                groups[9].add("Bash")
        elif name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
            for image_name, label in (("postgres", "PostgreSQL"), ("mysql", "MySQL"),
                                      ("mariadb", "MariaDB"), ("mongo", "MongoDB"),
                                      ("redis", "Redis")):
                if re.search(r"(?im)^\s*image:\s*['\"]?(?:docker\.io/)?(?:library/)?"
                             + image_name + r"(?=[:@\s'\"]|$)", content):
                    groups[2].add(label)
        elif name.endswith(".tf"):
            for provider, label in (("aws", "AWS"), ("azurerm", "Azure"), ("google", "Google Cloud")):
                if re.search(r'(?m)^\s*provider\s+"' + provider + r'"\s*\{', content):
                    groups[5].add(label)
        elif path.lower().startswith(".github/workflows/"):
            if re.search(r"(?m)^\s*(?:push|pull_request)\s*:", content) and re.search(
                    r"\b(?:pytest|ruff|mvn test|gradle test|npm test|go test|cargo test)\b", content):
                groups[6].add("CI/CD")
        elif name == "setup.cfg":
            import configparser
            config = configparser.ConfigParser(interpolation=None)
            config.read_string(content)
            for line in config.get("options", "install_requires", fallback="").splitlines():
                add_package(groups, dependency_name(line))
    except (ValueError, SyntaxError, TypeError, AttributeError, KeyError):
        # Unsupported/malformed manifests are not positive detection evidence.
        return
    except Exception as error:
        # XML/config parser errors should not stop the profile update.
        if isinstance(error, (OSError, RuntimeError, MemoryError)):
            raise
        return

def engineering_skills(repos):
    groups = [set() for _ in SKILL_CATEGORIES]
    # User-approved manual override: place recognized names into their group.
    for label in MANUAL_SKILLS:
        if label in LANGUAGE_NAMES:
            groups[0].add(label)
        elif label in {"Linux", "Bash", "PowerShell", "Windows", "macOS", "Git"}:
            groups[6 if label == "Git" else 9].add(label)
        else:
            for i, mapping in PACKAGE_GROUPS.items():
                if label in mapping.values():
                    groups[i].add(label)
    for repo in repos:
        if (repo.get("fork") or repo.get("private") or repo.get("disabled")
                or repo["name"].lower() == USERNAME.lower()
                or repo["name"].lower().endswith(".github.io")):
            continue
        base = "/repos/" + quote(repo["full_name"], safe="/")
        languages = request_json(base + "/languages")
        groups[0].update(name for name, size in languages.items()
                         if size > 0 and name in LANGUAGE_NAMES)
        if languages.get("Shell", 0): groups[9].add("Shell")
        if languages.get("PowerShell", 0): groups[9].add("PowerShell")
        if languages.get("SQL", 0): groups[2].add("SQL")
        try:
            branch = quote(repo.get("default_branch") or "main", safe="")
            tree = request_json(base + "/git/trees/" + branch + "?recursive=1")
        except HTTPError as error:
            if error.code in (404, 409):
                print("No readable default-branch tree for " + repo["full_name"])
                continue
            raise
        if tree.get("truncated"):
            print("Partial tree for " + repo["full_name"])
        files = [f for f in tree.get("tree", []) if f.get("type") == "blob"
                 and f.get("mode") != "120000"
                 and not (set(f["path"].lower().split("/")[:-1]) & IGNORED_DIRS)]
        if files:
            groups[6].update({"Git", "GitHub"})
        manifests, sources = [], []
        for f in files:
            path = f["path"]
            file_evidence(groups, path)
            name = path.lower().rsplit("/", 1)[-1]
            if not (0 < f.get("size", 0) <= 100_000) or not f.get("sha"):
                continue
            if (name in {"pyproject.toml", "pipfile", "package.json", "pom.xml", "setup.cfg"}
                or (name.startswith("requirements") and name.endswith((".txt", ".in")))
                or name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
                or name.endswith(".tf") or path.lower().startswith(".github/workflows/")):
                manifests.append(f)
            elif name.endswith((".py", ".sh", ".bash")):
                sources.append(f)
        # Bounded sampling keeps API requests reasonable. Prefer manifests and entry points.
        manifests.sort(key=lambda f: (f["path"].count("/"), f["path"]))
        sources.sort(key=lambda f: (f["path"].rsplit("/", 1)[-1] not in
            {"main.py", "app.py", "manage.py", "test_main.py", "conftest.py"},
            f["path"].count("/"), f["path"]))
        for f in manifests[:20] + sources[:12]:
            try:
                blob = request_json(base + "/git/blobs/" + f["sha"])
                if blob.get("encoding") == "base64":
                    content = base64.b64decode(blob["content"]).decode("utf-8", errors="replace")
                    manifest_evidence(groups, f["path"], content)
            except HTTPError as error:
                if error.code != 404: raise
    return groups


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
            + text(760, 66, "</>", "#D1FAE5", 32, 700, "middle")
            + text(26, 45, "Shaik Amair Ahmed", "#FFFFFF", 30, 700)
            + text(26, 75, "Software Engineering · Cybersecurity",
                   "#D1FAE5", 16))
    return svg(820, 108, body, "Shaik Amair Ahmed")

INTRO_LINES = (
    "I'm a Computer Science undergraduate and SOC Analyst with a strong interest in",
    "backend engineering, applied AI, and secure software development.",
    "I enjoy exploring system internals and building reliable, scalable applications",
    "that solve real-world problems.",
)
INTRO = " ".join(INTRO_LINES)


def intro_card(p, mobile=False):
    lines = ([line for pair in (INTRO_LINES[:2], INTRO_LINES[2:])
              for line in textwrap.wrap(" ".join(pair), width=36)] if mobile else INTRO_LINES)
    w, h = (400 if mobile else 820), 56 + 23 * len(lines)
    x = 19 if mobile else 26
    body = panel(w, h, p) + text(x, 30, "About Me", p["green"], 18, 700)
    for i, line in enumerate(lines):
        body += text(x, 56 + i * 23, line, p["text"], 16)
    return svg(w, h, body, INTRO)


def button(label, color, mobile=False):
    w, h = (200, 44) if mobile else (410, 44)
    body = f'<rect width="{w}" height="{h}" rx="7" fill="{color}"/>'
    body += text(w/2, 28, label, "#FFFFFF", 16, 700, "middle")
    return svg(w, h, body, label)


def responsive_picture(stem, alt, width="100%"):
    base = "assets/profile/" + stem
    return (
        f'<picture><source media="(min-width: 900px) and (prefers-color-scheme: dark)" '
        f'srcset="{base}-dark.svg"/>'
        f'<source media="(min-width: 900px)" srcset="{base}-light.svg"/>'
        f'<source media="(prefers-color-scheme: dark)" srcset="{base}-mobile-dark.svg"/>'
        f'<img width="{width}" src="{base}-mobile-light.svg" alt="{esc(alt)}"/></picture>')


def contact_row():
    links = []
    for stem, label, url in [
        ("portfolio-v8", "Portfolio", "https://shaikamairahmed.com/"),
        ("linkedin-green-v11", "LinkedIn", "https://www.linkedin.com/in/shaikamairahmed/"),
    ]:
        base = "assets/profile/" + stem
        pic = (f'<picture><source media="(min-width: 900px)" srcset="{base}.svg"/>'
               f'<img width="49%" src="{base}-mobile.svg" alt="{label}"/></picture>')
        links.append(f'<a href="{url}">{pic}</a>')
    return '<p align="center">' + " ".join(links) + '</p>'


def repo_card(repo, p):
    w, h = 400, 136
    accent = p["green"]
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

def analytics(user, repos, p, mobile=True):
    """Six statistics and an independent streak card."""
    c = user["contributionsCollection"]
    calendar = c["contributionCalendar"]
    current, longest = streaks(calendar)
    metrics = [
        ("Total stars", sum(r["stargazers_count"] for r in repos)),
        ("Commits · 1y", c["totalCommitContributions"]),
        ("Pull requests · 1y", c["totalPullRequestContributions"]),
        ("Issues · 1y", c["totalIssueContributions"]),
        ("Public repos", len(repos)),
        ("Contributions · 1y", calendar["totalContributions"]),
    ]
    if mobile:
        width, height, cols = 400, 218, 2
    else:
        width, height, cols = 820, 108, 6
    body = panel(width, height, p)
    body += text(18, 25, "GitHub Statistics", p["text"], 15 if mobile else 18, 700)
    for i, (label, value) in enumerate(metrics):
        x = (i % cols + 0.5) * width / cols
        y = 58 + (i // cols) * 60
        body += text(x, y, f"{value:,}", p["green"], 24 if mobile else 27, 700, "middle")
        body += text(x, y+19, label, p["muted"], 12 if mobile else 13, 700, anchor="middle")
    stats = svg(width, height, body, "GitHub statistics")

    body = panel(width, 108, p)
    body += text(18, 25, "Contribution Streaks", p["text"], 15 if mobile else 18, 700)
    for x, label, value in [(width/4, "Current streak · days", current),
                            (width*3/4, "Longest streak · days", longest)]:
        body += text(x, 59, f"{value:,}", p["gold"], 25 if mobile else 28, 700, "middle")
        body += text(x, 82, label, p["muted"], 12 if mobile else 14, 700, anchor="middle")
    streak = svg(width, 108, body, "Contribution streaks")

    return stats, streak


def skills_card(groups, p, mobile=False):
    """Display the same evidence in ten desktop categories or five mobile groups."""
    width = 400 if mobile else 820
    if mobile:
        columns = [[(title, set().union(*(groups[i] for i in indices)))
                    for title, indices in MOBILE_GROUPS]]
    else:
        columns = [[(SKILL_CATEGORIES[i], groups[i]) for i in range(start, start+5)]
                   for start in (0, 5)]
    column_width = 368 if mobile else 384
    body = ""
    bottom = 45
    for index, column in enumerate(columns):
        x0 = 16 + index * 410
        y = 52
        for title, names in column:
            if not names:
                continue
            body += text(x0, y, title, p["green"], 14, 700)
            y += 12
            x = x0
            for name in sorted(names, key=str.casefold):
                # Generous width for the font plus comfortable interior padding.
                w = max(42, len(name) * 7.8 + 20)
                if x > x0 and x + w > x0 + column_width:
                    x = x0
                    y += 30
                body += (f'<rect x="{x}" y="{y}" width="{w:.1f}" height="24" rx="5" '
                         f'fill="{p["track"]}" stroke="{p["border"]}"/>')
                body += text(x + 10, y+16, name, p["text"], 12, 600)
                x += w + 6
            y += 48
        bottom = max(bottom, y)
    if not any(groups):
        body += text(16, 60, "No repository technologies detected yet.", p["muted"], 14)
        bottom = 76
    height = max(84, bottom - 10)
    body = panel(width, height, p) + text(16, 27, "Engineering Skills", p["text"], 18, 700) + body
    return svg(width, height, body, "Engineering Skills")


def skills_picture():
    return responsive_picture("skills-v8", "Engineering Skills")


def recent_calendar(calendar):
    """Filter to six rolling calendar months; retain original date/week boundaries."""
    days = [date.fromisoformat(d["date"]) for w in calendar["weeks"]
            for d in w["contributionDays"]]
    if not days:
        return {"weeks": [], "totalContributions": 0}
    latest = max(days)
    year, month0 = divmod(latest.year * 12 + latest.month - 1 - 6, 12)
    cutoff = date(year, month0 + 1, min(latest.day, monthrange(year, month0 + 1)[1]))
    weeks = []
    for week in calendar["weeks"]:
        segment = [d for d in week["contributionDays"]
                   if cutoff < date.fromisoformat(d["date"]) <= latest]
        if segment:
            weeks.append({"contributionDays": segment})
    return {"weeks": weeks, "totalContributions": sum(
        d["contributionCount"] for w in weeks for d in w["contributionDays"])}


def contribution_card(calendar, p, mode):
    """Full-width desktop six-month panel, with larger, square cells."""
    palette = (["#E1E6E4", "#9BE9A8", "#40C463", "#30A14E", "#216E39"]
               if mode == "light" else
               ["#30363D", "#0E4429", "#006D32", "#26A641", "#39D353"])
    levels = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
              "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    weeks = calendar["weeks"]
    step = min(27, 748 / max(len(weeks), 1))
    side = min(21, step-3)
    body = panel(820, 264, p)
    dates = [date.fromisoformat(d["date"]) for week in weeks for d in week["contributionDays"]]
    title = f"{min(dates):%b %Y} – {max(dates):%b %Y}" if dates else "No data"
    body += text(18, 29, title, p["text"], 18, 700)
    seen, last_label_x = set(), -100
    for col, week in enumerate(weeks):
        x = 57 + col * step
        for day in week["contributionDays"]:
            when = date.fromisoformat(day["date"])
            month = (when.year, when.month)
            if month not in seen and x - last_label_x >= 36:
                body += text(x, 52, when.strftime("%b"), p["muted"], 14, 700)
                last_label_x = x
                seen.add(month)
            row = (when.weekday() + 1) % 7
            count = day["contributionCount"]
            level = levels.get(day.get("contributionLevel"), 0 if count == 0 else 1)
            body += (f'<rect x="{x:.2f}" y="{63+row*23}" width="{side:.2f}" height="{side:.2f}" '
                     f'rx="3" fill="{palette[level]}"><title>{when.isoformat()}: {count} contributions</title></rect>')
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        body += text(12, 63+row*23+15, label, p["muted"], 13, 700)
    body += text(590, 246, "Less", p["muted"], 13)
    for i, color in enumerate(palette):
        body += f'<rect x="{630+i*23}" y="231" width="19" height="19" rx="3" fill="{color}"/>'
    body += text(751, 246, "More", p["muted"], 13)
    return svg(820, 264, body, "Daily GitHub contributions: " + title)


def mobile_contribution_card(calendar, p, mode):
    """One six-month card, with weeks wrapped into two rows for larger squares."""
    palette = (["#E1E6E4", "#9BE9A8", "#40C463", "#30A14E", "#216E39"]
               if mode == "light" else
               ["#30363D", "#0E4429", "#006D32", "#26A641", "#39D353"])
    levels = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
              "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    weeks = calendar["weeks"]
    halfway = (len(weeks) + 1) // 2
    segments = (weeks[:halfway], weeks[halfway:])
    dates = [date.fromisoformat(d["date"]) for w in weeks for d in w["contributionDays"]]
    title = f"{min(dates):%b %Y} – {max(dates):%b %Y}" if dates else "No data"
    body = panel(400, 392, p)
    body += text(15, 25, title, p["text"], 17, 700)
    step = min(24, 342 / max(halfway, 1))
    for index, segment in enumerate(segments):
        top = 55 + index * 161
        seen = set()
        last_x = -100
        for col, week in enumerate(segment):
            x = 44 + col * step
            for day in week["contributionDays"]:
                when = date.fromisoformat(day["date"])
                month = (when.year, when.month)
                if month not in seen and x - last_x >= 33:
                    body += text(x, top-8, when.strftime("%b"), p["muted"], 12, 700)
                    last_x = x
                    seen.add(month)
                row = (when.weekday() + 1) % 7
                count = day["contributionCount"]
                level = levels.get(day.get("contributionLevel"), 0 if count == 0 else 1)
                body += (f'<rect x="{x:.2f}" y="{top + row*20}" width="18" height="18" '
                         f'rx="2.5" fill="{palette[level]}">'
                         f'<title>{when.isoformat()}: {count} contributions</title></rect>')
        for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
            body += text(10, top + row*20 + 13, label, p["muted"], 11, 700)
    body += text(223, 378, "Less", p["muted"], 12)
    for i, color in enumerate(palette):
        body += f'<rect x="{253+i*19}" y="365" width="16" height="16" rx="2" fill="{color}"/>'
    body += text(351, 378, "More", p["muted"], 12)
    return svg(400, 392, body, "Daily GitHub contributions: " + title)


def calendar_picture():
    return responsive_picture("contributions-v8", "Daily contributions over the last six months")


def md_text(value):
    return "".join(f"&#{ord(c)};" if c in "|[]*_`~\\<>&!" else c
                   for c in " ".join(str(value).split()))

def contribution_activity():
    """Fetch recent public development activity, excluding automation."""
    try:
        events = request_json(f"/users/{USERNAME}/events/public?per_page=100")
    except (URLError, TimeoutError) as error:
        print(f"Public activity temporarily unavailable: {error}")
        return None
    rows = []
    for event in sorted(events, key=lambda e: e["created_at"], reverse=True):
        if event.get("actor", {}).get("login", "").lower() != USERNAME.lower():
            continue
        name = event.get("repo", {}).get("name", "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
            continue
        base = "https://github.com/" + quote(name, safe="/")
        kind = event.get("type")
        payload = event.get("payload") or {}
        action = payload.get("action", "")
        if kind == "PushEvent":
            head = payload.get("head") or ""
            branch = (payload.get("ref") or "").removeprefix("refs/heads/")
            detail = "Pushed commits" + (f" to {branch}" if branch else "")
            if re.fullmatch(r"[0-9a-fA-F]{7,64}", head):
                detail = md_text(detail) + f" · [`{head[:7]}`]({base}/commit/{head})"
            else:
                detail = md_text(detail)
        elif kind in {"PullRequestEvent", "IssuesEvent"}:
            obj = payload.get("pull_request" if kind == "PullRequestEvent" else "issue") or {}
            number = obj.get("number") or payload.get("number")
            label = "pull request" if kind == "PullRequestEvent" else "issue"
            detail = md_text(f"{action.capitalize() or 'Updated'} {label}")
            if isinstance(number, int) and number > 0:
                dest = "pull" if kind == "PullRequestEvent" else "issues"
                detail += f" [#{number}]({base}/{dest}/{number})"
        elif kind == "CreateEvent":
            detail = md_text("Created " + str(payload.get("ref_type") or "repository item"))
        elif kind == "ReleaseEvent":
            detail = md_text("Published release" if action == "published" else "Updated release")
        else:
            continue
        day = event["created_at"][:10]
        rows.append(f"- **{md_text(day)}** · [{md_text(name)}]({base}) — {detail}")
        if len(rows) == 5:
            break
    if not rows:
        return "No recent public development activity available."
    return "\n".join(rows)

def repo_picture(stem, alt):
    base = f"assets/profile/{stem}"
    return (f'<picture><source media="(min-width: 1280px) and (prefers-color-scheme: dark)" srcset="{base}-wide-dark.svg"/>'
            f'<source media="(min-width: 1280px)" srcset="{base}-wide-light.svg"/>'
            f'<source media="(prefers-color-scheme: dark)" srcset="{base}-compact-dark.svg"/>'
            f'<img src="{base}-compact-light.svg" alt="{esc(alt)}"/></picture>')


def scaled_repo_card(card, width):
    # Keep the original viewBox so labels, borders and spacing scale together.
    return card.replace('width="400" height="136"',
                        f'width="{width}" height="{width * 136 / 400:g}"', 1)


def replace_section(source, name, content):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError(f"Missing or duplicate {name} markers.")
    a, b = source.index(start), source.index(end)
    if a > b:
        raise ValueError(f"Invalid {name} marker order.")
    return source[:a] + start + "\n\n" + content + "\n\n" + source[b:]

def generate(user, repos, skills, activity=None):
    selected = choose_projects(user, repos)
    calendar = recent_calendar(user["contributionsCollection"]["contributionCalendar"])
    # Validate the template before changing output files.
    source = README.read_text(encoding="utf-8")
    source = source.replace("assets/profile/linkedin-gold-v9", "assets/profile/linkedin-green-v11")
    source = source.replace("assets/profile/linkedin-v8", "assets/profile/linkedin-green-v11")
    # Upgrade the original header only; never replace custom profile text.
    old_header = '<img width="100%" src="assets/profile/header.svg" alt="Shaik Amair Ahmed — Software Engineering · Computer Science · Cybersecurity"/>'
    new_header = ('<picture><source media="(min-width: 900px)" srcset="assets/profile/header.svg"/>'
                  '<img width="100%" src="assets/profile/header-mobile.svg" '
                  'alt="Shaik Amair Ahmed — Software Engineering · Computer Science · Cybersecurity"/></picture>')
    source = source.replace(old_header, new_header, 1)
    source = source.replace(
        'alt="Shaik Amair Ahmed — Software Engineering · Computer Science · Cybersecurity"',
        'alt="Shaik Amair Ahmed — Software Engineering · Cybersecurity"')
    source = source.replace("Computer Science undergraduate at Louisiana Tech University and SOC Analyst,",
                            "Computer Science undergraduate and SOC Analyst,", 1)
    source = source.replace("assets/profile/linkedin-mint-v10", "assets/profile/linkedin-green-v11")
    old_intro = ("Computer Science undergraduate and SOC Analyst, interested in building "
                 "reliable software, backend systems, and secure applications.")
    source = re.sub("^" + re.escape(old_intro) + "$", responsive_picture("intro-v3", INTRO),
                    source, count=1, flags=re.MULTILINE)
    source = re.sub(r'^<picture><source [^\n]*?srcset="assets/profile/intro-v[12]-dark[.]svg"[^\n]*?</picture>$',
                    responsive_picture("intro-v3", INTRO), source, count=1, flags=re.MULTILINE)
    # Remove the formerly generated email link (without embedding the address).
    source = re.sub(r"[ \t]*\[!\[Email\]\(assets/profile/email\.svg\)\]\(mailto:[^\r\n)]+\)", "", source)
    portfolio = "[![Portfolio](assets/profile/portfolio.svg)](https://shaikamairahmed.com/)"
    linkedin = "[![LinkedIn](assets/profile/linkedin.svg)](https://www.linkedin.com/in/shaikamairahmed/)"
    source = source.replace(portfolio + " " + linkedin, contact_row(), 1)
    links = []
    for index, repo in enumerate(selected, 1):
        image = repo_picture(f"repo-{index}", repo["full_name"])
        links.append(f'<a href="{esc(repo["url"])}">{image}</a>')
        print("PINNED " + repo["full_name"])
    rows = ['<p align="center">' + " ".join(links[i:i+2]) + '</p>'
            for i in range(0, len(links), 2)]
    source = replace_section(source, "REPOS", "\n\n".join(rows) or "No pinned repositories.")
    source = replace_section(source, "ANALYTICS",
        '<p align="center">' + responsive_picture("stats-v8", "GitHub statistics")
        + '</p>\n\n' + skills_picture()
        + '\n\n<p align="center">' + responsive_picture("streaks-v8", "Contribution streaks") + '</p>')
    # Remove only the previously generated recent-commit table, if installed.
    old_start, old_end = "<!-- COMMITS:START -->", "<!-- COMMITS:END -->"
    if source.count(old_start) == 1 and source.count(old_end) == 1:
        a, b = source.index(old_start), source.index(old_end)
        if a < b:
            heading = "## Recent Commits"
            prefix = source[:a]
            if prefix.rstrip().endswith(heading):
                a = prefix.rfind(heading)
            source = source[:a].rstrip() + "\n\n" + source[b+len(old_end):].lstrip()
    if "<!-- CALENDAR:START -->" not in source and "<!-- CALENDAR:END -->" not in source:
        source = source.rstrip() + "\n\n## Contribution Calendar\n\n<!-- CALENDAR:START -->\n<!-- CALENDAR:END -->\n"
    source = replace_section(source, "CALENDAR",
        f'**{calendar["totalContributions"]:,} contributions in the last 6 months**\n\n'
        + '<p align="center">' + calendar_picture() + '</p>')
    # Rename only our generated calendar heading if a prior version used it.
    source = source.replace("## Contribution Activity\n\n<!-- CALENDAR:START -->",
                            "## Contribution Calendar\n\n<!-- CALENDAR:START -->", 1)
    if activity is not None:
        if "<!-- ACTIVITY:START -->" not in source and "<!-- ACTIVITY:END -->" not in source:
            source = source.rstrip() + "\n\n## Contribution Activity\n\n<!-- ACTIVITY:START -->\n<!-- ACTIVITY:END -->\n"
        source = replace_section(source, "ACTIVITY", activity)
    else:
        print("Keeping existing activity section, if present.")
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_svg("header.svg", header())
    write_svg("header-mobile.svg", svg(400, 106,
        '<defs><linearGradient id="g"><stop stop-color="#064E3B"/>'
        '<stop offset="1" stop-color="#0D9488"/></linearGradient></defs>'
        '<rect width="400" height="106" rx="12" fill="url(#g)"/>'
        + text(371, 34, "</>", "#D1FAE5", 25, 700, "end")
        + text(17, 34, "Shaik Amair Ahmed", "#FFFFFF", 25, 700)
        + text(17, 70, "Software Engineering · Cybersecurity", "#D1FAE5", 15),
        "Shaik Amair Ahmed"))
    for stem, label, color in [("portfolio-v8", "Portfolio", "#087F5B"),
                               ("linkedin-green-v11", "LinkedIn", "#087F5B")]:
        write_svg(stem + ".svg", button(label, color))
        write_svg(stem + "-mobile.svg", button(label, color, mobile=True))
    (ASSETS / "email.svg").unlink(missing_ok=True)
    for mode, theme in THEMES.items():
        write_svg(f"intro-v3-{mode}.svg", intro_card(theme))
        write_svg(f"intro-v3-mobile-{mode}.svg", intro_card(theme, mobile=True))
        for index, repo in enumerate(selected, 1):
            card = repo_card(repo, theme)
            write_svg(f"repo-{index}-{mode}.svg", card)
            for size, width in (("compact", 360), ("wide", 415)):
                write_svg(f"repo-{index}-{size}-{mode}.svg", scaled_repo_card(card, width))
        stats, streak = analytics(user, repos, theme, mobile=False)
        mobile_stats, mobile_streak = analytics(user, repos, theme, mobile=True)
        write_svg(f"stats-v8-{mode}.svg", stats)
        write_svg(f"stats-v8-mobile-{mode}.svg", mobile_stats)
        write_svg(f"skills-v8-{mode}.svg", skills_card(skills, theme))
        write_svg(f"skills-v8-mobile-{mode}.svg", skills_card(skills, theme, mobile=True))
        write_svg(f"streaks-v8-{mode}.svg", streak)
        write_svg(f"streaks-v8-mobile-{mode}.svg", mobile_streak)
        write_svg(f"contributions-v8-{mode}.svg", contribution_card(calendar, theme, mode))
        write_svg(f"contributions-v8-mobile-{mode}.svg", mobile_contribution_card(calendar, theme, mode))
        # Keep prior non-sensitive assets for older cached README revisions.
    # Remove only obsolete numbered card assets generated by this script.
    for index in range(len(selected)+1, MAX_REPOS+1):
        for mode in THEMES:
            for suffix in ("", "-wide", "-compact"):
                (ASSETS / f"repo-{index}{suffix}-{mode}.svg").unlink(missing_ok=True)
    if README.read_text(encoding="utf-8") != source:
        README.write_text(source, encoding="utf-8")
    print("Profile generated successfully.")

def main():
    user = github_profile()
    repos = public_repositories()
    generate(user, repos, engineering_skills(repos), contribution_activity())

if __name__ == "__main__":
    main()
