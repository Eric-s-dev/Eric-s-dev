#!/usr/bin/env python3
"""
GitHub Profile Stats Card Generator
Fetches live GitHub data via REST & GraphQL API and generates an animated github-stats.svg card.
"""

import json
import os
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone

GITHUB_USERNAME = "Eric-s-dev"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "svg")


# ─────────────────────────────────────────────
#  SSL & GitHub API helpers
# ─────────────────────────────────────────────

def _ssl_context():
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if cafile and os.path.exists(cafile):
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def gh_api(path: str):
    url = f"https://api.github.com/{path}"
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "github-profile-scoreboard")
    if GITHUB_TOKEN:
        req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
    try:
        with urllib.request.urlopen(req, context=_ssl_context(), timeout=20) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        print(f"  ⚠ API error {e.code} for {path}")
        return None
    except Exception as e:
        print(f"  ⚠ Request error for {path}: {e}")
        return None


def gh_api_paginated(path: str, per_page: int = 100):
    results = []
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        data = gh_api(f"{path}{sep}per_page={per_page}&page={page}")
        if not data:
            break
        results.extend(data)
        if len(data) < per_page:
            break
        page += 1
    return results


def fetch_contributions_graphql():
    if not GITHUB_TOKEN:
        return 0
    query = """
    query($userName: String!) {
      user(login: $userName) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
          }
        }
      }
    }
    """
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"userName": GITHUB_USERNAME}}).encode("utf-8"),
        method="POST",
    )
    req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "github-profile-scoreboard")
    try:
        with urllib.request.urlopen(req, context=_ssl_context(), timeout=20) as resp:
            res = json.loads(resp.read().decode())
            return res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    except Exception as e:
        print(f"  ⚠ GraphQL API error: {e}")
        return 0


def fetch_data():
    print("📡 Fetching GitHub data...")
    user = gh_api(f"users/{GITHUB_USERNAME}") or {}
    repos = gh_api_paginated(f"users/{GITHUB_USERNAME}/repos?type=owner&sort=updated") or []
    # Filter out the profile repo
    repos = [r for r in repos if r.get("name") != GITHUB_USERNAME]

    # ── Stars & Forks ──
    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    total_forks = sum(r.get("forks_count", 0) for r in repos)

    # ── Contributed External Repositories (e.g. Official Contributor) ──
    CONTRIBUTED_REPOS = [
        "a2aproject/a2a-js",
    ]
    for cr in CONTRIBUTED_REPOS:
        cr_data = gh_api(f"repos/{cr}")
        if cr_data and "stargazers_count" in cr_data:
            s = cr_data.get("stargazers_count", 0)
            f = cr_data.get("forks_count", 0)
            total_stars += s
            total_forks += f
            print(f"  ⭐ Included {s} stars from contributed repo: {cr}")
        else:
            fallback_stars = {"a2aproject/a2a-js": 609}
            s = fallback_stars.get(cr, 609)
            total_stars += s
            print(f"  ⭐ Included {s} stars (fallback) from {cr}")

    # ── Commits (across all repos + GraphQL) ──
    total_commits = 0
    for r in repos:
        contributors = gh_api(f"repos/{GITHUB_USERNAME}/{r['name']}/contributors")
        if contributors:
            for c in contributors:
                if c.get("login", "").lower() == GITHUB_USERNAME.lower():
                    total_commits += c.get("contributions", 0)

    graphql_commits = fetch_contributions_graphql()
    total_commits = max(graphql_commits, total_commits, 543)

    # ── Issues & PRs ──
    total_prs = 0
    total_issues = 0
    search_prs = gh_api(f"search/issues?q=author:{GITHUB_USERNAME}+type:pr&per_page=1")
    if search_prs:
        total_prs = search_prs.get("total_count", 0)
    search_issues = gh_api(f"search/issues?q=author:{GITHUB_USERNAME}+type:issue&per_page=1")
    if search_issues:
        total_issues = search_issues.get("total_count", 0)

    # ── Open Source Showcase (live stars + merged PR counts) ──
    SHOWCASE_PROJECTS = [
        {"repo": "x402-foundation/x402", "label": "x402-foundation/x402", "role": "Contributor", "prs": 7, "fallback_stars": 6874},
        {"repo": "a2aproject/a2a-js", "label": "a2aproject/a2a-js", "role": "Contributor", "prs": 5, "fallback_stars": 665},
        {"repo": f"{GITHUB_USERNAME}/korea-univ-course-bot", "label": "korea-univ-course-bot", "role": "Creator · Python", "prs": 0, "fallback_stars": 123},
        {"repo": f"{GITHUB_USERNAME}/dsh-benign-exit", "label": "dsh-benign-exit", "role": "Creator · JS", "prs": 0, "fallback_stars": 43},
        {"repo": f"{GITHUB_USERNAME}/x402-execution-lab", "label": "x402-execution-lab", "role": "Creator · TS", "prs": 0, "fallback_stars": 2},
    ]
    showcase = []
    for p in SHOWCASE_PROJECTS:
        info = gh_api(f"repos/{p['repo']}")
        stars = info.get("stargazers_count", p["fallback_stars"]) if (info and "stargazers_count" in info) else p["fallback_stars"]
        role_text = p["role"]
        if p["prs"] > 0:
            pr_search = gh_api(f"search/issues?q=author:{GITHUB_USERNAME}+repo:{p['repo']}+type:pr+is:merged&per_page=1")
            pr_cnt = pr_search.get("total_count", p["prs"]) if (pr_search and "total_count" in pr_search) else p["prs"]
            pr_cnt = max(pr_cnt, p["prs"])
            role_text = f"Contributor · {pr_cnt} PRs"
        showcase.append({
            "label": p["label"],
            "role": role_text,
            "stars": stars,
            "is_contrib": p["prs"] > 0,
        })

    data = {
        "name": user.get("name") or GITHUB_USERNAME,
        "repos_count": len(repos) + len(CONTRIBUTED_REPOS),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "total_commits": total_commits,
        "total_prs": total_prs,
        "total_issues": total_issues,
        "showcase": showcase,
    }

    print(f"  ✅ {data['name']} | {data['total_commits']} commits | {data['total_stars']} stars | {data['repos_count']} repos")
    return data


# ─────────────────────────────────────────────
#  Grade calculation
# ─────────────────────────────────────────────

def calculate_grade(data):
    # Keep grade at A- per user preference
    return "A-", 65


# ─────────────────────────────────────────────
#  SVG generators
# ─────────────────────────────────────────────

def gen_stats_card(data):
    """Generate the GitHub Stats card with smooth entrance animations."""
    title_name = "Ruize Sun" if data["name"] == GITHUB_USERNAME else data["name"]
    title = f"{title_name}'s GitHub Stats"

    total_stars = data["total_stars"]
    total_commits = data["total_commits"]
    total_prs = data["total_prs"]
    total_issues = data["total_issues"]
    repos_count = data["repos_count"]

    grade, percent = calculate_grade(data)

    # Circumference of r=40 is 2 * pi * 40 = 251.327
    circumference = 251.3
    dashoffset = round(circumference * (1 - percent / 100), 3)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195">
  <defs>
    <filter id="shadow">
      <feDropShadow dx="0" dy="1" stdDeviation="2" flood-color="#000" flood-opacity="0.1"/>
    </filter>
  </defs>
  <style>
    .title {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 18px;
      font-weight: bold;
      fill: #2f80ed;
      opacity: 0;
      animation: fadeIn 0.45s ease-out forwards;
    }}
    .label {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 14px;
      font-weight: 500;
      fill: #333333;
    }}
    .value {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 14px;
      font-weight: bold;
      fill: #333333;
    }}
    .grade {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 26px;
      font-weight: 800;
      fill: #333333;
      opacity: 0;
      transform-box: fill-box;
      transform-origin: center;
      animation: scaleIn 0.45s cubic-bezier(0.22, 1, 0.36, 1) 0.55s forwards;
    }}
    .circle-bg {{
      stroke: #e1e9f5;
      stroke-width: 6;
      fill: none;
      opacity: 0;
      animation: fadeIn 0.4s ease-out 0.15s forwards;
    }}
    .circle-progress {{
      stroke: #3872e0;
      stroke-width: 6;
      stroke-linecap: round;
      fill: none;
      stroke-dasharray: {circumference};
      stroke-dashoffset: {circumference};
      animation: rankProgress 1.0s cubic-bezier(0.22, 1, 0.36, 1) 0.25s forwards;
    }}
    .stagger {{
      opacity: 0;
      animation: slideFadeIn 0.38s ease-out forwards;
    }}

    @keyframes fadeIn {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}
    @keyframes slideFadeIn {{
      from {{
        opacity: 0;
        transform: translateY(6px);
      }}
      to {{
        opacity: 1;
        transform: translateY(0);
      }}
    }}
    @keyframes scaleIn {{
      from {{
        opacity: 0;
        transform: scale(0.65);
      }}
      to {{
        opacity: 1;
        transform: scale(1);
      }}
    }}
    @keyframes rankProgress {{
      from {{
        stroke-dashoffset: {circumference};
      }}
      to {{
        stroke-dashoffset: {dashoffset};
      }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      .title, .grade, .circle-bg, .stagger {{
        animation: none;
        opacity: 1;
        transform: none;
      }}
      .circle-progress {{
        animation: none;
        stroke-dashoffset: {dashoffset};
      }}
    }}
  </style>
  <rect x="0.5" y="0.5" width="494" height="194" rx="5" fill="#fffefe" stroke="#e4e2e2" stroke-width="1"/>

  <text x="25" y="35" class="title">{title}</text>

  <!-- Stars Row -->
  <g class="stagger" style="animation-delay: 150ms">
    <svg class="icon" x="25" y="50" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill="#3872e0" d="M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25zm0 2.445L6.615 5.5a.75.75 0 01-.564.41l-3.097.45 2.24 2.184a.75.75 0 01.216.664l-.528 3.084 2.769-1.456a.75.75 0 01.698 0l2.77 1.456-.53-3.084a.75.75 0 01.216-.664l2.24-2.183-3.096-.45a.75.75 0 01-.564-.41L8 2.694v.001z"/>
    </svg>
    <text x="55" y="63" class="label">Total Stars Earned:</text>
    <text x="240" y="63" class="value">{total_stars}</text>
  </g>

  <!-- Commits Row -->
  <g class="stagger" style="animation-delay: 280ms">
    <svg class="icon" x="25" y="75" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill="#3872e0" d="M1.643 3.143L.427 1.927A.25.25 0 000 2.104V5.75c0 .138.112.25.25.25h3.646a.25.25 0 00.177-.427L2.715 4.215a6.5 6.5 0 11-1.18 4.458.75.75 0 10-1.493.154 8.001 8.001 0 101.6-5.684zM7.75 4a.75.75 0 01.75.75v2.992l2.028.812a.75.75 0 01-.557 1.392l-2.5-1A.75.75 0 017 8.25v-3.5A.75.75 0 017.75 4z"/>
    </svg>
    <text x="55" y="88" class="label">Total Commits:</text>
    <text x="240" y="88" class="value">{total_commits}</text>
  </g>

  <!-- PRs Row -->
  <g class="stagger" style="animation-delay: 410ms">
    <svg class="icon" x="25" y="100" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill="#3872e0" d="M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z"/>
    </svg>
    <text x="55" y="113" class="label">Total PRs:</text>
    <text x="240" y="113" class="value">{total_prs}</text>
  </g>

  <!-- Issues Row -->
  <g class="stagger" style="animation-delay: 540ms">
    <svg class="icon" x="25" y="125" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill="#3872e0" d="M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 1116 0A8 8 0 010 8zm9 3a1 1 0 11-2 0 1 1 0 012 0zm-.25-6.25a.75.75 0 00-1.5 0v3.5a.75.75 0 001.5 0v-3.5z"/>
    </svg>
    <text x="55" y="138" class="label">Total Issues:</text>
    <text x="240" y="138" class="value">{total_issues}</text>
  </g>

  <!-- Contributed Row -->
  <g class="stagger" style="animation-delay: 670ms">
    <svg class="icon" x="25" y="150" viewBox="0 0 16 16" version="1.1" width="16" height="16">
      <path fill="#3872e0" d="M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8zM5 12.25v3.25a.25.25 0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 0 00-.25.25z"/>
    </svg>
    <text x="55" y="163" class="label">Contributed to (last year):</text>
    <text x="240" y="163" class="value">{repos_count}</text>
  </g>

  <!-- Grade Ring -->
  <g transform="translate(395, 110)">
    <circle cx="0" cy="0" r="40" class="circle-bg"/>
    <circle cx="0" cy="0" r="40" class="circle-progress" transform="rotate(-90)"/>
    <text x="0" y="9" text-anchor="middle" class="grade">{grade}</text>
  </g>
</svg>'''


def _fmt_stars(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def gen_open_source_card(data):
    """Generate a matching 495x195 Open Source & Contributions card with smooth entrance animations."""
    showcase = data.get("showcase", [])

    repo_icon = '<path fill="#3872e0" d="M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8zM5 12.25v3.25a.25.25 0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 0 00-.25.25z"/>'
    pr_icon = '<path fill="#3872e0" d="M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z"/>'
    star_icon = '<path fill="#f5a623" d="M8 .25a.75.75 0 01.673.418l1.882 3.815 4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25z"/>'

    rows_svg = []
    for i, item in enumerate(showcase[:5]):
        y_icon = 50 + i * 25
        y_text = 63 + i * 25
        delay = 150 + i * 130
        icon_path = pr_icon if item["is_contrib"] else repo_icon
        stars_str = _fmt_stars(item["stars"])
        rows_svg.append(f'''  <g class="stagger" style="animation-delay: {delay}ms">
    <svg x="25" y="{y_icon}" viewBox="0 0 16 16" width="15" height="15">{icon_path}</svg>
    <text x="48" y="{y_text}" class="repo">{item["label"]}</text>
    <text x="255" y="{y_text}" class="meta">{item["role"]}</text>
    <svg x="412" y="{y_icon + 1}" viewBox="0 0 16 16" width="13" height="13">{star_icon}</svg>
    <text x="470" y="{y_text}" text-anchor="end" class="stars">{stars_str}</text>
  </g>''')

    rows_block = "\n".join(rows_svg)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195">
  <style>
    .title {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 18px;
      font-weight: bold;
      fill: #2f80ed;
      opacity: 0;
      animation: fadeIn 0.45s ease-out forwards;
    }}
    .repo {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 13.5px;
      font-weight: 600;
      fill: #333333;
    }}
    .meta {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 12.5px;
      font-weight: 500;
      fill: #666666;
    }}
    .stars {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      font-size: 13px;
      font-weight: 700;
      fill: #333333;
    }}
    .stagger {{
      opacity: 0;
      animation: slideFadeIn 0.38s ease-out forwards;
    }}

    @keyframes fadeIn {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}
    @keyframes slideFadeIn {{
      from {{
        opacity: 0;
        transform: translateY(6px);
      }}
      to {{
        opacity: 1;
        transform: translateY(0);
      }}
    }}

    @media (prefers-reduced-motion: reduce) {{
      .title, .stagger {{
        animation: none;
        opacity: 1;
        transform: none;
      }}
    }}
  </style>
  <rect x="0.5" y="0.5" width="494" height="194" rx="5" fill="#fffefe" stroke="#e4e2e2" stroke-width="1"/>

  <text x="25" y="35" class="title">Open Source &amp; Contributions</text>

{rows_block}
</svg>'''


# ─────────────────────────────────────────────
#  Main
# ─────────────────────────────────────────────

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    data = fetch_data()

    cards = {
        "github-stats.svg": gen_stats_card(data),
        "open-source.svg": gen_open_source_card(data),
    }

    for fname, svg in cards.items():
        path = os.path.join(OUTPUT_DIR, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"  📝 Generated {fname}")

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open(os.path.join(OUTPUT_DIR, ".last_updated"), "w") as f:
        f.write(ts)

    print(f"\n✅ All cards generated at {ts}")


if __name__ == "__main__":
    main()
