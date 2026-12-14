#!/usr/bin/env python3
"""
GitHub Profile Neofetch Card, Link Buttons & Pac-Man Contribution Graph Generator
Generates dark_mode.svg, light_mode.svg, link_*_*.svg, and pacman_*.svg for sunruize93-cmyk.
"""

import json
import math
import os
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

GITHUB_USERNAME = "sunruize93-cmyk"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SVG_DIR = os.path.join(BASE_DIR, "svg")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
CACHE_DIR = os.path.join(BASE_DIR, "cache")

# Contributed external repositories whose stars are included in total stars
CONTRIBUTED_REPOS = [
    "a2aproject/a2a-js",
]

FALLBACK_STARS = {
    "a2aproject/a2a-js": 609,
}

# Profile configuration (customizable)
PROFILE = {
    "header": "eric@nestlinker",
    "os": "macOS",
    "host": "Seoul, South Korea",
    "org": "Korea University",
    "kernel": "Founder @ NestLinker · AI Eng",
    "ide": "Antigravity, Cursor, VSCode",
    "lang_prog": "TypeScript, Python, JS, Swift",
    "lang_comp": "HTML, CSS, SQL, JSON, GraphQL",
    "lang_real": "Chinese, English, Korean",
    "focus_ai": "A2A Protocol, Agents, x402, MCP",
    "focus_web": "Next.js, Node.js, Full-Stack",
    "opensource": "a2aproject/a2a-js Contributor",
    "email": "sunruize93@gmail.com",
    "linkedin": "ruize-sun-43b800397",
    "website": "nestlinker.com",
}


# ─────────────────────────────────────────────
#  SSL & GitHub API helpers
# ─────────────────────────────────────────────

def _ssl_context():
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if cafile and os.path.exists(cafile):
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def gh_api(path: str, retries: int = 2):
    url = f"https://api.github.com/{path}"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", "github-profile-neofetch")
        if GITHUB_TOKEN:
            req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
        try:
            with urllib.request.urlopen(req, context=_ssl_context(), timeout=20) as resp:
                if resp.status == 202:
                    # GitHub is computing stats asynchronously
                    time.sleep(1.5)
                    continue
                body = resp.read().decode()
                return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (202, 502, 503) and attempt < retries:
                time.sleep(1.5)
                continue
            print(f"  ⚠ API error {e.code} for {path}")
            return None
        except Exception as e:
            print(f"  ⚠ Request error for {path}: {e}")
            return None
    return None


def gh_api_paginated(path: str, per_page: int = 100):
    results = []
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        data = gh_api(f"{path}{sep}per_page={per_page}&page={page}")
        if not data or not isinstance(data, list):
            break
        results.extend(data)
        if len(data) < per_page:
            break
        page += 1
    return results


def gh_graphql(query: str, variables: dict):
    if not GITHUB_TOKEN:
        return None
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        method="POST",
    )
    req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "github-profile-neofetch")
    try:
        with urllib.request.urlopen(req, context=_ssl_context(), timeout=20) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        print(f"  ⚠ GraphQL API error: {e}")
        return None


def fetch_contributions_graphql():
    query = """
    query($userName: String!) {
      user(login: $userName) {
        repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) {
          totalCount
        }
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    res = gh_graphql(query, {"userName": GITHUB_USERNAME})
    if not res or "data" not in res or not res["data"].get("user"):
        return 0, 0, []
    user_node = res["data"]["user"]
    contributed_count = user_node.get("repositoriesContributedTo", {}).get("totalCount", 0)
    cc = user_node.get("contributionsCollection", {})
    cal = cc.get("contributionCalendar", {})
    total_contribs = cal.get("totalContributions", 0)
    weeks = cal.get("weeks", [])
    return total_contribs, contributed_count, weeks


def fetch_loc(repos):
    """Fetch total additions & deletions across owned non-fork repos, with local JSON cache."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, "loc.json")
    cache = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r") as f:
                cache = json.load(f)
        except Exception:
            cache = {}

    total_add = 0
    total_del = 0
    updated = False

    for r in repos:
        if r.get("fork"):
            continue
        name = r.get("name", "")
        pushed_at = r.get("pushed_at", "")
        cached = cache.get(name)
        if cached and cached.get("pushed_at") == pushed_at and cached.get("add", 0) >= 0:
            total_add += cached["add"]
            total_del += cached["del"]
            continue

        stats = gh_api(f"repos/{GITHUB_USERNAME}/{name}/stats/contributors", retries=1)
        repo_add, repo_del = 0, 0
        if isinstance(stats, list):
            for c in stats:
                author = (c.get("author") or {}).get("login", "")
                if author.lower() == GITHUB_USERNAME.lower():
                    for w in c.get("weeks", []):
                        repo_add += w.get("a", 0)
                        repo_del += w.get("d", 0)
            cache[name] = {"pushed_at": pushed_at, "add": repo_add, "del": repo_del}
            updated = True
        elif cached:
            repo_add = cached.get("add", 0)
            repo_del = cached.get("del", 0)

        total_add += repo_add
        total_del += repo_del

    if updated:
        try:
            with open(cache_path, "w") as f:
                json.dump(cache, f, indent=2)
        except Exception:
            pass

    return total_add, total_del


def fetch_data():
    print("📡 Fetching GitHub data...")
    user = gh_api(f"users/{GITHUB_USERNAME}") or {}
    repos = gh_api_paginated(f"users/{GITHUB_USERNAME}/repos?type=owner&sort=updated") or []
    own_repos = [r for r in repos if r.get("name") != GITHUB_USERNAME]

    # ── Stars ──
    total_stars = sum(r.get("stargazers_count", 0) for r in own_repos)
    for cr in CONTRIBUTED_REPOS:
        cr_data = gh_api(f"repos/{cr}")
        if cr_data and "stargazers_count" in cr_data:
            s = cr_data.get("stargazers_count", 0)
            total_stars += s
            print(f"  ⭐ Included {s} stars from contributed repo: {cr}")
        else:
            s = FALLBACK_STARS.get(cr, 609)
            total_stars += s
            print(f"  ⭐ Included {s} stars (fallback) from {cr}")

    # ── Contributions & Calendar ──
    graphql_contribs, contributed_repos_count, weeks = fetch_contributions_graphql()
    total_commits = max(graphql_contribs, 543)
    contributed_repos_count = max(contributed_repos_count, len(CONTRIBUTED_REPOS))

    # ── Lines of Code ──
    loc_add, loc_del = fetch_loc(own_repos)
    loc_net = max(loc_add - loc_del, 0)

    data = {
        "repos_count": len(own_repos) + len(CONTRIBUTED_REPOS),
        "contributed_count": contributed_repos_count,
        "total_stars": total_stars,
        "total_commits": total_commits,
        "followers": user.get("followers", 0),
        "loc_net": loc_net,
        "loc_add": loc_add,
        "loc_del": loc_del,
        "weeks": weeks,
    }

    print(
        f"  ✅ {PROFILE['header']} | {data['total_commits']:,} commits | "
        f"{data['total_stars']:,} stars | {data['repos_count']} repos | "
        f"LOC {data['loc_net']:,} (+{data['loc_add']:,} / -{data['loc_del']:,})"
    )
    return data


# ─────────────────────────────────────────────
#  ASCII Art loader
# ─────────────────────────────────────────────

def load_ascii(mode: str):
    path = os.path.join(ASSETS_DIR, f"ascii_{mode}.txt")
    if os.path.exists(path):
        with open(path, "r") as f:
            return [line.rstrip("\n") for line in f.readlines()]
    return ["(no ascii art found)"]


# ─────────────────────────────────────────────
#  Neofetch Card SVG Generator
# ─────────────────────────────────────────────

LINE_WIDTH = 58


def _dot_line(key_parts, value_str, total_width=LINE_WIDTH):
    """Build a `. Key: ...... Value` tspan fragment with exact dot-leader alignment."""
    # key_parts is a list of strings joined by '.' e.g. ["Languages", "Programming"]
    key_plain = ".".join(key_parts)
    # Visual layout: ". " + key_plain + ": " + dots + " " + value_str
    used = 2 + len(key_plain) + 2 + 1 + len(value_str)
    dots_len = max(total_width - used, 2)
    dots = "." * dots_len

    key_svg = ".".join(f'<tspan class="key">{escape(p)}</tspan>' for p in key_parts)
    return (
        f'<tspan class="cc">. </tspan>{key_svg}:<tspan class="cc"> </tspan>'
        f'<tspan class="cc">{dots}</tspan><tspan class="cc"> </tspan>'
        f'<tspan class="value">{escape(value_str)}</tspan>'
    )


def _section_header(title: str, total_width=LINE_WIDTH):
    prefix = f"- {title} -"
    dash_count = max(total_width - len(prefix) - 1, 4)
    return f"{escape(prefix)}" + ("—" * dash_count) + "-"


def _title_header(title: str, total_width=LINE_WIDTH):
    prefix = f"{title} -"
    dash_count = max(total_width - len(prefix) - 1, 4)
    return f'<tspan class="title">{escape(title)}</tspan> -' + ("—" * dash_count) + "-"


def _two_col_stat(left_key, left_val, left_extra_plain, left_extra_svg, right_key, right_val, total_width=LINE_WIDTH):
    """Build a two-column stat line like:
    . Repos: ...... 24 {Contributed: 5} | Stars: ........ 785
    """
    sep = " | "
    left_target = 34
    right_target = total_width - left_target - len(sep)

    # Left side: ". " + left_key + ": " + dots + " " + left_val + left_extra_plain
    l_used = 2 + len(left_key) + 2 + 1 + len(left_val) + len(left_extra_plain)
    l_dots = "." * max(left_target - l_used, 2)

    # Right side: right_key + ": " + dots + " " + right_val
    r_used = len(right_key) + 2 + 1 + len(right_val)
    r_dots = "." * max(right_target - r_used, 2)

    return (
        f'<tspan class="cc">. </tspan><tspan class="key">{escape(left_key)}</tspan>:<tspan class="cc"> </tspan>'
        f'<tspan class="cc">{l_dots}</tspan><tspan class="cc"> </tspan>'
        f'<tspan class="value">{escape(left_val)}</tspan>{left_extra_svg}'
        f' | <tspan class="key">{escape(right_key)}</tspan>:<tspan class="cc"> </tspan>'
        f'<tspan class="cc">{r_dots}</tspan><tspan class="cc"> </tspan>'
        f'<tspan class="value">{escape(right_val)}</tspan>'
    )


def _loc_line(loc_net: int, loc_add: int, loc_del: int, total_width=LINE_WIDTH):
    net_s = f"{loc_net:,}"
    add_s = f"{loc_add:,}"
    del_s = f"{loc_del:,}"
    val_plain = f"{net_s} ( {add_s}++, {del_s}-- )"
    key = "Lines of Code"
    used = 2 + len(key) + 2 + 1 + len(val_plain)
    dots = "." * max(total_width - used, 2)
    return (
        f'<tspan class="cc">. </tspan><tspan class="key">{key}</tspan>:<tspan class="cc"> </tspan>'
        f'<tspan class="cc">{dots}</tspan><tspan class="cc"> </tspan>'
        f'<tspan class="value">{net_s}</tspan> ( '
        f'<tspan class="addColor">{add_s}</tspan><tspan class="addColor">++</tspan>, '
        f'<tspan class="delColor">{del_s}</tspan><tspan class="delColor">--</tspan> )'
    )


def gen_neofetch_card(data: dict, mode: str) -> str:
    if mode == "dark":
        bg = "#161b22"
        fg = "#c9d1d9"
        key_color = "#F76E0A"
        val_color = "#a5d6ff"
        add_color = "#3fb950"
        del_color = "#f85149"
        cc_color = "#616e7f"
    else:
        bg = "#ffffff"
        fg = "#24292f"
        key_color = "#bc4c00"
        val_color = "#0550ae"
        add_color = "#1a7f37"
        del_color = "#cf222e"
        cc_color = "#8c959f"

    ascii_lines = load_ascii(mode)
    # Vertically center ASCII art in 551px height
    line_h = 12.78
    total_ascii_h = len(ascii_lines) * line_h
    start_y = (551.0 - total_ascii_h) / 2.0 + 10.0

    ascii_tspans = []
    for i, line in enumerate(ascii_lines):
        if line:
            y = start_y + i * line_h
            ascii_tspans.append(f'<tspan x="15" y="{y:.2f}">{escape(line)}</tspan>')

    # Right column lines (25 rows from y=31 to y=511, step 20, plus cursor at y=531)
    contrib_plain = f" {{Contributed: {data['contributed_count']}}}"
    contrib_svg = f' {{<tspan class="key">Contributed</tspan>: <tspan class="value">{data["contributed_count"]}</tspan>}}'

    right_rows = [
        (31, _title_header(PROFILE["header"])),
        (51, _dot_line(["OS"], PROFILE["os"])),
        (71, _dot_line(["Host"], PROFILE["host"])),
        (91, _dot_line(["Org"], PROFILE["org"])),
        (111, _dot_line(["Kernel"], PROFILE["kernel"])),
        (131, _dot_line(["IDE"], PROFILE["ide"])),
        (151, '<tspan class="cc">.</tspan>'),
        (171, _dot_line(["Languages", "Programming"], PROFILE["lang_prog"])),
        (191, _dot_line(["Languages", "Computer"], PROFILE["lang_comp"])),
        (211, _dot_line(["Languages", "Real"], PROFILE["lang_real"])),
        (231, '<tspan class="cc">.</tspan>'),
        (251, _dot_line(["Focus", "AI"], PROFILE["focus_ai"])),
        (271, _dot_line(["Focus", "Web"], PROFILE["focus_web"])),
        (291, _dot_line(["OpenSource"], PROFILE["opensource"])),
        (311, '<tspan class="cc">.</tspan>'),
        (331, _section_header("Contact")),
        (351, _dot_line(["Email"], PROFILE["email"])),
        (371, _dot_line(["LinkedIn"], PROFILE["linkedin"])),
        (391, _dot_line(["Website"], PROFILE["website"])),
        (411, '<tspan class="cc">.</tspan>'),
        (431, _section_header("GitHub Stats")),
        (
            451,
            _two_col_stat(
                "Repos",
                f"{data['repos_count']}",
                contrib_plain,
                contrib_svg,
                "Stars",
                f"{data['total_stars']:,}",
            ),
        ),
        (
            471,
            _two_col_stat(
                "Commits",
                f"{data['total_commits']:,}",
                "",
                "",
                "Followers",
                f"{data['followers']:,}",
            ),
        ),
        (491, _loc_line(data["loc_net"], data["loc_add"], data["loc_del"])),
        (
            531,
            '<tspan class="key">&gt; </tspan><tspan class="value">█'
            '<animate attributeName="opacity" values="1;0" dur="1.06s" calcMode="discrete" repeatCount="indefinite"/>'
            "</tspan>",
        ),
    ]

    right_tspans = [f'<tspan x="447" y="{y}">{content}</tspan>' for y, content in right_rows]

    border_rect = (
        f'<rect width="1018px" height="551px" fill="{bg}" rx="15"/>'
        if mode == "dark"
        else f'<rect x="0.5" y="0.5" width="1017px" height="550px" fill="{bg}" stroke="#d0d7de" stroke-width="1" rx="15"/>'
    )

    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        '<svg xmlns="http://www.w3.org/2000/svg" width="1018px" height="551px" viewBox="0 0 1018 551"\n'
        '     font-family="ConsolasFallback,Consolas,Menlo,monospace">\n'
        "<style>\n"
        "@font-face {\n"
        "  src: local('Consolas'), local('Consolas Bold');\n"
        "  font-family: 'ConsolasFallback';\n"
        "  font-display: swap;\n"
        "  size-adjust: 109%;\n"
        "}\n"
        f".key {{fill: {key_color};}}\n"
        f".value {{fill: {val_color};}}\n"
        f".title {{fill: {key_color}; font-weight: bold;}}\n"
        f".addColor {{fill: {add_color};}}\n"
        f".delColor {{fill: {del_color};}}\n"
        f".cc {{fill: {cc_color};}}\n"
        "text, tspan {white-space: pre;}\n"
        "</style>\n"
        f"{border_rect}\n"
        f'<text fill="{fg}" font-size="11.51px" class="ascii">\n'
        + "\n".join(ascii_tspans)
        + "\n</text>\n"
        f'<text fill="{fg}" font-size="16px">\n'
        + "\n".join(right_tspans)
        + "\n</text>\n"
        "</svg>\n"
    )


# ─────────────────────────────────────────────
#  Pixel-Art Link Button SVGs
# ─────────────────────────────────────────────

def gen_link_button(kind: str, mode: str) -> str:
    if mode == "dark":
        border = "#363c43"
        bg = "#161b22"
        fg = "#c9d1d9"
        accent_map = {
            "portfolio": "#F76E0A",
            "linkedin": "#a5d6ff",
            "email": "#D97757",
        }
    else:
        border = "#d0d7de"
        bg = "#ffffff"
        fg = "#24292f"
        accent_map = {
            "portfolio": "#bc4c00",
            "linkedin": "#0550ae",
            "email": "#cf6a4c",
        }

    accent = accent_map[kind]

    if kind == "portfolio":
        bx_outer, bx_inner = "3", "6"
        label = "PORTFOLIO"
        icon_x, text_x = "110.44", "137.44"
        icon = (
            f'<g fill="{accent}" transform="translate({icon_x},28.5)">'
            '<path d="M-15 -13.5h30v3h-30zM-15 -10.5h3v3h-3zM12 -10.5h3v3h-3zM-15 -7.5h3v3h-3z'
            'M-9 -7.5h3v3h-3zM12 -7.5h3v3h-3zM-15 -4.5h3v3h-3zM-6 -4.5h3v3h-3zM12 -4.5h3v3h-3z'
            'M-15 -1.5h3v3h-3zM-9 -1.5h3v3h-3zM12 -1.5h3v3h-3zM-15 1.5h3v3h-3zM12 1.5h3v3h-3z'
            'M-15 4.5h30v3h-30zM-3 7.5h6v3h-6zM-9 10.5h18v3h-18z"/>'
            '<path d="M-3 -1.5h9v3h-9z">'
            '<animate attributeName="opacity" values="1;0" keyTimes="0.0000;0.5000" '
            'dur="1.06s" calcMode="discrete" repeatCount="indefinite"/></path></g>'
        )
    elif kind == "linkedin":
        bx_outer, bx_inner = "7.66667", "10.6667"
        label = "LINKEDIN"
        icon_x, text_x = "120.50", "147.50"
        icon = (
            f'<g fill="{accent}" transform="translate({icon_x},28.5)"><g>'
            '<animateTransform attributeName="transform" type="translate" values="0,0;0,-3;0,0" '
            'keyTimes="0;0.8;0.9" dur="2.0s" calcMode="discrete" repeatCount="indefinite"/>'
            '<path d="M-12 -15h24v3h-24zM-15 -12h30v3h-30zM-15 -9h6v3h-6zM-6 -9h21v3h-21z'
            'M-15 -6h30v3h-30zM-15 -3h6v3h-6zM-6 -3h3v3h-3zM6 -3h9v3h-9zM-15 0h6v3h-6z'
            'M-6 0h3v3h-3zM0 0h6v3h-6zM9 0h6v3h-6zM-15 3h6v3h-6zM-6 3h3v3h-3zM0 3h6v3h-6z'
            'M9 3h6v3h-6zM-15 6h6v3h-6zM-6 6h3v3h-3zM0 6h6v3h-6zM9 6h6v3h-6zM-15 9h30v3h-30z'
            'M-12 12h24v3h-24z"/></g></g>'
        )
    else:  # email
        bx_outer, bx_inner = "12.3333", "15.3333"
        label = "EMAIL"
        icon_x, text_x = "141.36", "168.36"
        icon = (
            f'<g fill="{accent}" transform="translate({icon_x},28.5)"><g>'
            '<animateTransform attributeName="transform" type="translate" '
            'values="0,0;-3,0;3,0;-3,0;3,0;0,0" keyTimes="0;0.7;0.74;0.78;0.82;0.86" '
            'dur="2.4s" calcMode="discrete" repeatCount="indefinite"/>'
            '<path d="M-15 -12h30v3h-30zM-15 -9h6v3h-6zM9 -9h6v3h-6zM-15 -6h3v3h-3zM-9 -6h3v3h-3z'
            'M6 -6h3v3h-3zM12 -6h3v3h-3zM-15 -3h3v3h-3zM-6 -3h3v3h-3zM3 -3h3v3h-3zM12 -3h3v3h-3z'
            'M-15 0h3v3h-3zM-3 0h6v3h-6zM12 0h3v3h-3zM-15 3h3v3h-3zM12 3h3v3h-3zM-15 6h3v3h-3z'
            'M12 6h3v3h-3zM-15 9h30v3h-30z"/></g></g>'
        )

    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        '<svg xmlns="http://www.w3.org/2000/svg" width="339.333px" height="60px"\n'
        '     viewBox="0 0 339.333 60" font-family="ConsolasFallback,Consolas,Menlo,monospace">\n'
        "<style>\n"
        "@font-face {\n"
        "  src: local('Consolas'), local('Consolas Bold');\n"
        "  font-family: 'ConsolasFallback';\n"
        "  font-display: swap;\n"
        "  size-adjust: 109%;\n"
        "}\n"
        "text {white-space: pre;}\n"
        ".px {shape-rendering: crispEdges;}\n"
        "</style>\n"
        '<g class="px">\n'
        f'<path d="M{bx_outer} 0h324v3h3v54h-3v3h-324v-3h-3v-54h3z" fill="{border}"/>\n'
        f'<path d="M{bx_inner} 3h318v3h3v48h-3v3h-318v-3h-3v-48h3z" fill="{bg}"/>\n'
        f'<rect x="{bx_inner}" y="54" width="318" height="3" fill="{accent}"/>\n'
        f"{icon}\n"
        "</g>\n"
        f'<text x="{text_x}" y="34.80" font-size="18px" fill="{fg}">{label}</text>\n'
        "</svg>\n"
    )


# ─────────────────────────────────────────────
#  Animated Pac-Man Contribution Graph SVG
# ─────────────────────────────────────────────

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def gen_pacman_svg(data: dict, mode: str) -> str:
    if mode == "dark":
        bg = "#161b22"
        fg = "#c9d1d9"
        muted = "#616e7f"
        levels = ["#282d34", "#4c5259", "#70767e", "#979ea6", "#c9d1d9"]
        pacman_color = "#F76E0A"
        ghost_color = "#D97757"
        border_rect = f'<rect width="1018px" height="224px" fill="{bg}" rx="15"/>'
    else:
        bg = "#ffffff"
        fg = "#24292f"
        muted = "#6e7781"
        levels = ["#ebedf0", "#c9d1d9", "#8c959f", "#57606a", "#24292f"]
        pacman_color = "#bc4c00"
        ghost_color = "#D97757"
        border_rect = f'<rect x="0.5" y="0.5" width="1017px" height="223px" fill="{bg}" stroke="#d0d7de" stroke-width="1" rx="15"/>'

    weeks = data.get("weeks") or []
    # Fallback synthetic grid if weeks unavailable (e.g. unauthenticated run)
    if not weeks:
        weeks = [
            {
                "contributionDays": [
                    {"date": f"2026-01-{(w % 28) + 1:02d}", "contributionCount": 0, "contributionLevel": "NONE"}
                    for _ in range(7)
                ]
            }
            for w in range(53)
        ]

    num_cols = len(weeks)
    cell_size = 14
    step = 18
    grid_x0 = 53
    grid_y0 = 63

    # Build grid[row][col] = (count, level_idx, date_str)
    grid = [[(0, 0, "") for _ in range(num_cols)] for _ in range(7)]
    for col, w in enumerate(weeks):
        days = w.get("contributionDays", [])
        for row, d in enumerate(days[:7]):
            lvl = LEVEL_MAP.get(d.get("contributionLevel", "NONE"), 0)
            cnt = d.get("contributionCount", 0)
            grid[row][col] = (cnt, lvl, d.get("date", ""))

    # Build serpentine path across all 7 rows
    # Row 0: left -> right, Row 1: right -> left, ... Row 6: left -> right, then exit right
    # Total duration ~32s
    dur = 32.0
    start_delay = 0.04  # brief pause before Pac-Man starts moving
    exit_frac = 0.94

    # Compute exact serpentine waypoints & cell visit times
    # Each row traversal has (num_cols - 1) horizontal steps + 1 vertical step (between rows)
    horiz_steps = max(num_cols - 1, 1)
    total_steps = 7 * horiz_steps + 6  # 6 vertical transitions
    active_span = exit_frac - start_delay

    def step_to_t(s):
        return start_delay + (s / total_steps) * active_span

    # Cell center coordinates
    def cell_cx(c):
        return grid_x0 + c * step + cell_size / 2.0

    def cell_cy(r):
        return grid_y0 + r * step + cell_size / 2.0

    # Record visit time for every (row, col)
    visit_events = []  # (t, count, row, col, level)
    cur_step = 0
    path_pts = []  # (t, x, y, angle)

    # Initial position at (row=0, col=0)
    path_pts.append((0.0, cell_cx(0), cell_cy(0), 0))
    path_pts.append((start_delay, cell_cx(0), cell_cy(0), 0))

    for r in range(7):
        ltr = (r % 2 == 0)
        cols_order = range(num_cols) if ltr else range(num_cols - 1, -1, -1)
        angle = 0 if ltr else 180
        for idx_in_row, c in enumerate(cols_order):
            t = step_to_t(cur_step + idx_in_row)
            cnt, lvl, _ = grid[r][c]
            visit_events.append((t, cnt, r, c, lvl))
        end_c = (num_cols - 1) if ltr else 0
        t_row_end = step_to_t(cur_step + horiz_steps)
        path_pts.append((t_row_end, cell_cx(end_c), cell_cy(r), 90 if r < 6 else 0))
        cur_step += horiz_steps
        if r < 6:
            cur_step += 1
            t_next_row = step_to_t(cur_step)
            next_angle = 180 if ltr else 0
            path_pts.append((t_next_row, cell_cx(end_c), cell_cy(r + 1), next_angle))

    # Exit off right edge
    exit_x = 1220.0
    path_pts.append((0.985, exit_x, cell_cy(6), 0))
    path_pts.append((1.0, exit_x, cell_cy(6), 0))

    # Build month labels along top
    month_labels = []
    last_month = None
    for col, w in enumerate(weeks):
        days = w.get("contributionDays", [])
        if not days:
            continue
        date_str = days[0].get("date", "")
        if len(date_str) >= 7:
            m = int(date_str[5:7])
            if m != last_month:
                if last_month is not None or col == 0:
                    x = grid_x0 + col * step
                    if not month_labels or (x - month_labels[-1][0]) >= 32:
                        month_labels.append((x, MONTH_NAMES[m - 1]))
                last_month = m

    month_svg = "".join(
        f'<text x="{x}" y="53" font-size="11px" fill="{muted}">{m}</text>'
        for x, m in month_labels
    )

    # Day labels on left (Mon=1, Wed=3, Fri=5)
    day_svg = (
        f'<text x="15" y="{grid_y0 + 1 * step + 11}" font-size="11px" fill="{muted}">Mon</text>'
        f'<text x="15" y="{grid_y0 + 3 * step + 11}" font-size="11px" fill="{muted}">Wed</text>'
        f'<text x="15" y="{grid_y0 + 5 * step + 11}" font-size="11px" fill="{muted}">Fri</text>'
    )

    # Contribution cells: each cell switches to level-0 color when Pac-Man eats it!
    cell_elems = []
    visit_map = {(r, c): t for t, _, r, c, _ in visit_events}
    for r in range(7):
        y = grid_y0 + r * step
        for c in range(num_cols):
            x = grid_x0 + c * step
            cnt, lvl, _ = grid[r][c]
            fill = levels[lvl]
            if lvl == 0:
                cell_elems.append(f'<use href="#d" x="{x}" y="{y}" fill="{fill}"/>')
            else:
                t_eat = visit_map[(r, c)]
                cell_elems.append(
                    f'<use href="#d" x="{x}" y="{y}" fill="{fill}">'
                    f'<animate attributeName="fill" values="{fill};{levels[0]}" '
                    f'keyTimes="0;{t_eat:.5f}" dur="{dur:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
                    f"</use>"
                )

    # Animated counter in top-left ticking up as Pac-Man eats contributions (sampled to ~45 steps for small SVG size)
    total_contribs = data["total_commits"]
    raw_running = []
    acc = 0
    for t, cnt, _, _, _ in visit_events:
        if cnt > 0:
            acc += cnt
            raw_running.append((t, acc))

    # Scale if total_contribs differs slightly from calendar sum (e.g. restricted contributions)
    cal_sum = acc if acc > 0 else 1
    scale = total_contribs / cal_sum if acc > 0 else 1.0

    # Downsample counter frames to at most 45 clean steps
    counter_steps = [(0.0, 0)]
    if raw_running:
        stride = max(1, len(raw_running) // 42)
        for i in range(0, len(raw_running), stride):
            t, val = raw_running[i]
            counter_steps.append((t, min(int(round(val * scale)), total_contribs)))
        if counter_steps[-1][1] != total_contribs:
            counter_steps.append((raw_running[-1][0], total_contribs))
    else:
        counter_steps.append((0.5, total_contribs))

    num_width = max(len(f"{total_contribs:,}"), 5)
    counter_tspans = []
    for i, (t_start, val) in enumerate(counter_steps):
        val_str = f"{val:,}".rjust(num_width)
        if i == 0:
            t_next = counter_steps[1][0] if len(counter_steps) > 1 else 1.0
            counter_tspans.append(
                f'<tspan x="15" visibility="visible">'
                f'<animate attributeName="visibility" values="visible;hidden" '
                f'keyTimes="0.00000;{t_next:.5f}" dur="{dur:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
                f"{val_str}</tspan>"
            )
        elif i == len(counter_steps) - 1:
            counter_tspans.append(
                f'<tspan x="15" visibility="hidden">'
                f'<animate attributeName="visibility" values="hidden;visible" '
                f'keyTimes="0.00000;{t_start:.5f}" dur="{dur:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
                f"{val_str}</tspan>"
            )
        else:
            t_next = counter_steps[i + 1][0]
            counter_tspans.append(
                f'<tspan x="15" visibility="hidden">'
                f'<animate attributeName="visibility" values="hidden;visible;hidden" '
                f'keyTimes="0.00000;{t_start:.5f};{t_next:.5f}" dur="{dur:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
                f"{val_str}</tspan>"
            )

    label_x = 15 + num_width * 8.6 + 8

    # Legend on bottom right (matching reference layout)
    legend_x = 875
    legend_svg = (
        f'<text x="{legend_x - 36}" y="209" font-size="11px" fill="{muted}">Less</text>'
        + "".join(
            f'<rect x="{legend_x + i * 16}" y="199" width="12" height="12" rx="2" fill="{levels[i]}"/>'
            for i in range(5)
        )
        + f'<text x="{legend_x + 86}" y="209" font-size="11px" fill="{muted}">More</text>'
    )

    # Pac-Man translation + rotation animations
    pm_vals = ";".join(f"{x:.1f},{y:.1f}" for _, x, y, _ in path_pts)
    pm_times = ";".join(f"{t:.5f}" for t, _, _, _ in path_pts)
    pm_rot_vals = ";".join(str(a) for _, _, _, a in path_pts[:-1])
    pm_rot_times = ";".join(f"{t:.5f}" for t, _, _, _ in path_pts[:-1])

    pacman_sprite = (
        f'<g><animateTransform attributeName="transform" type="translate" values="{pm_vals}" '
        f'keyTimes="{pm_times}" dur="{dur:.2f}s" repeatCount="indefinite"/>'
        f'<g fill="{pacman_color}">'
        f'<animateTransform attributeName="transform" type="rotate" values="{pm_rot_vals}" '
        f'keyTimes="{pm_rot_times}" dur="{dur:.2f}s" calcMode="discrete" repeatCount="indefinite"/>'
        '<path d="M-5 -9h10v2h-10zM-7 -7h12v2h-12zM-9 -5h12v2h-12zM-9 -3h10v2h-10zM-9 -1h10v2h-10z'
        'M-9 1h10v2h-10zM-9 3h12v2h-12zM-7 5h12v2h-12zM-5 7h10v2h-10z">'
        '<animate attributeName="opacity" values="1;0;0;0" keyTimes="0;0.25;0.5;0.75" dur="0.24s" calcMode="discrete" repeatCount="indefinite"/></path>'
        '<path d="M-5 -9h10v2h-10zM-7 -7h14v2h-14zM-9 -5h18v2h-18zM-9 -3h14v2h-14zM-9 -1h10v2h-10z'
        'M-9 1h14v2h-14zM-9 3h18v2h-18zM-7 5h14v2h-14zM-5 7h10v2h-10z">'
        '<animate attributeName="opacity" values="0;1;0;1" keyTimes="0;0.25;0.5;0.75" dur="0.24s" calcMode="discrete" repeatCount="indefinite"/></path>'
        '<path d="M-5 -9h10v2h-10zM-7 -7h14v2h-14zM-9 -5h18v2h-18zM-9 -3h18v2h-18zM-9 -1h18v2h-18z'
        'M-9 1h18v2h-18zM-9 3h18v2h-18zM-7 5h14v2h-14zM-5 7h10v2h-10z">'
        '<animate attributeName="opacity" values="0;0;1;0" keyTimes="0;0.25;0.5;0.75" dur="0.24s" calcMode="discrete" repeatCount="indefinite"/></path>'
        "</g></g>"
    )

    # 3 cute trailing pixel ghosts chasing Pac-Man with staggered lag
    ghost_sprites = []
    for idx, lag in enumerate([0.012, 0.022, 0.032]):
        g_pts = [(0.0, -40.0 - idx * 32, cell_cy(0))]
        g_pts.append((start_delay, -40.0 - idx * 32, cell_cy(0)))
        for t, x, y, _ in path_pts[1:-1]:
            gt = min(t + lag, 0.995)
            g_pts.append((gt, x, y))
        g_pts.append((1.0, exit_x, cell_cy(6)))

        g_vals = ";".join(f"{x:.1f},{y:.1f}" for _, x, y in g_pts)
        g_times = ";".join(f"{t:.5f}" for t, _, _ in g_pts)
        ghost_sprites.append(
            f'<g><animateTransform attributeName="transform" type="translate" values="{g_vals}" '
            f'keyTimes="{g_times}" dur="{dur:.2f}s" repeatCount="indefinite"/>'
            f'<g fill="{ghost_color}">'
            '<path d="M-9 -7.5h18v1.5h-18zM-9 -6h18v1.5h-18zM-9 -4.5h1.5v1.5h-1.5zM-4.5 -4.5h9v1.5h-9z'
            'M7.5 -4.5h1.5v1.5h-1.5zM-9 -3h18v1.5h-18zM-9 -1.5h18v1.5h-18zM-9 0h18v1.5h-18z'
            'M-9 1.5h18v1.5h-18zM-9 3h18v1.5h-18z"/>'
            '<path d="M-9 4.5h3v1.5h-3zM-4.5 4.5h3v1.5h-3zM1.5 4.5h3v1.5h-3zM6 4.5h3v1.5h-3zM-9 6h3v1.5h-3zM6 6h3v1.5h-3z">'
            '<animate attributeName="opacity" values="1;0" keyTimes="0;0.5" dur="0.32s" calcMode="discrete" repeatCount="indefinite"/></path>'
            '<path d="M-9 4.5h3v1.5h-3zM-4.5 4.5h3v1.5h-3zM1.5 4.5h3v1.5h-3zM6 4.5h3v1.5h-3zM-4.5 6h3v1.5h-3zM1.5 6h3v1.5h-3z" opacity="0">'
            '<animate attributeName="opacity" values="0;1" keyTimes="0;0.5" dur="0.32s" calcMode="discrete" repeatCount="indefinite"/></path>'
            "</g></g>"
        )

    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        '<svg xmlns="http://www.w3.org/2000/svg" width="1018px" height="224px" viewBox="0 0 1018 224"\n'
        '     font-family="ConsolasFallback,Consolas,Menlo,monospace">\n'
        "<style>\n"
        "@font-face {\n"
        "  src: local('Consolas'), local('Consolas Bold');\n"
        "  font-family: 'ConsolasFallback';\n"
        "  font-display: swap;\n"
        "  size-adjust: 109%;\n"
        "}\n"
        "text, tspan {white-space: pre;}\n"
        ".px {shape-rendering: crispEdges;}\n"
        "</style>\n"
        '<defs><rect id="d" width="14" height="14" rx="3"/></defs>\n'
        f"{border_rect}\n"
        f'<text y="29" font-size="14px" fill="{fg}">'
        + "".join(counter_tspans)
        + f'<tspan x="{label_x:.1f}"> contributions in the last year</tspan></text>\n'
        f"{legend_svg}\n"
        f"{month_svg}\n"
        f"{day_svg}\n"
        "<g>\n"
        + "\n".join(cell_elems)
        + "\n</g>\n"
        '<g class="px">\n'
        + "\n".join(ghost_sprites)
        + "\n"
        + pacman_sprite
        + "\n</g>\n"
        "</svg>\n"
    )


# ─────────────────────────────────────────────
#  Main
# ─────────────────────────────────────────────

def main():
    os.makedirs(SVG_DIR, exist_ok=True)
    data = fetch_data()

    outputs = {
        "dark_mode.svg": gen_neofetch_card(data, "dark"),
        "light_mode.svg": gen_neofetch_card(data, "light"),
        "link_portfolio_dark.svg": gen_link_button("portfolio", "dark"),
        "link_portfolio_light.svg": gen_link_button("portfolio", "light"),
        "link_linkedin_dark.svg": gen_link_button("linkedin", "dark"),
        "link_linkedin_light.svg": gen_link_button("linkedin", "light"),
        "link_email_dark.svg": gen_link_button("email", "dark"),
        "link_email_light.svg": gen_link_button("email", "light"),
        "pacman_dark.svg": gen_pacman_svg(data, "dark"),
        "pacman_light.svg": gen_pacman_svg(data, "light"),
    }

    for filename, content in outputs.items():
        path = os.path.join(SVG_DIR, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"  📝 Generated svg/{filename}")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open(os.path.join(SVG_DIR, ".last_updated"), "w") as f:
        f.write(now + "\n")

    print(f"\n✅ All profile SVGs generated at {now}")


if __name__ == "__main__":
    main()
