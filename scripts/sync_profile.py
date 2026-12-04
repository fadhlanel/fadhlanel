#!/usr/bin/env python3
"""
Full GitHub profile sync: fetches live data, regenerates all dynamic assets.
Keeps: About Me (manual), Hero banner (manual), Contact (manual).
Updates: Activity panel, Tech stack, Featured projects, Stats badges.
"""

import json
import os
import pathlib
import urllib.request
from datetime import datetime, timedelta

LOGIN = "fadhlanel"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"

QUERY_USER = """
query($login:String!){
  user(login:$login){
    followers{totalCount}
    repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){
      totalCount
      nodes{
        name
        description
        stargazerCount
        forkCount
        primaryLanguage{name color}
        languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}
        updatedAt
        homepageUrl
        url
      }
    }
    contributionsCollection{
      contributionCalendar{
        totalContributions
        weeks{contributionDays{date contributionCount}}
      }
    }
  }
}
"""


def graphql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/json",
            "User-Agent": LOGIN,
        },
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.load(res)
    if "errors" in payload:
        raise SystemExit("GraphQL error: " + json.dumps(payload["errors"]))
    return payload["data"]["user"]


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def streaks(days):
    """Return (current_streak, longest_streak) for days list."""
    run, longest, runs = 0, 0, []
    for d in days:
        if d["contributionCount"]:
            run += 1
        else:
            runs.append(run)
            run = 0
    runs.append(run)
    longest = max(runs)
    # current streak: from today backwards
    current = 0
    for d in reversed(days):
        if d["contributionCount"]:
            current += 1
        elif current > 0:
            break
    return current, longest


def aggregate_languages(repos):
    """Sum language bytes across all repos."""
    total = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            total[name] = total.get(name, 0) + edge["size"]
    s = sum(total.values()) or 1
    return sorted(((n, v / s * 100) for n, v in total.items()), key=lambda x: -x[1])


def top_repos(repos, n=6):
    """Pick top repos by stars, then recent activity."""
    scored = []
    for r in repos:
        if r["stargazerCount"] == 0 and r["forkCount"] == 0:
            continue
        score = r["stargazerCount"] * 2 + r["forkCount"]
        scored.append((score, r))
    scored.sort(reverse=True)
    return [r for _, r in scored[:n]]


def build_activity(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    # filter to current year
    today = datetime.utcnow().date()
    year = today.year
    days = [d for d in days if d["date"].startswith(f"{year}-")]
    contributions = sum(d["contributionCount"] for d in days)
    current, longest = streaks(days)

    repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    followers = user["followers"]["totalCount"]
    langs = aggregate_languages(user["repositories"]["nodes"])
    top5 = langs[:5]
    rest = langs[5:]

    shades = ["#ffffff", "#c8c8c8", "#a0a0a0", "#787878", "#545454"]
    bar = []
    x = 34.0
    for (_, pct), shade in zip(top5, shades):
        w = round(792 * pct / 100)
        bar.append(f'<rect x="{int(x)}" y="312" width="{w}" height="10" fill="{shade}"/>')
        x += w

    legend = []
    x = 34.0
    for (name, pct), shade in zip(top5, shades):
        legend.append(f'<text x="{int(x)}" y="346" fill="{shade}">{name} {pct:.1f}%</text>')
        x += max(110, 32 + len(name) * 7 + 22)

    tail = " · ".join(f"{n} {p:.1f}%" for n, p in rest) or "no other languages"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="430" role="img"
 aria-label="GitHub activity: {plural(contributions, "contribution")} this year, {plural(repos, "public repo")}, {plural(stars, "star")}, {plural(followers, "follower")}, current streak {plural(current, "day")}, longest streak {plural(longest, "day")}, languages across repositories">
  <rect width="860" height="430" rx="14" fill="#111111"/>
  <text x="34" y="40" fill="#ffffff" font-family="Arial,sans-serif" font-size="18" font-weight="700">GITHUB ACTIVITY</text>
  <text x="34" y="66" fill="#999999" font-family="Arial,sans-serif" font-size="12">A quiet record of things built, learned, and shared.</text>
  <g font-family="Arial,sans-serif">
    <text x="34" y="112" fill="#ffffff" font-size="28" font-weight="700">{contributions}</text>
    <text x="34" y="134" fill="#999999" font-size="11">CONTRIBUTIONS THIS YEAR</text>
    <text x="280" y="112" fill="#ffffff" font-size="28" font-weight="700">{repos}</text>
    <text x="280" y="134" fill="#999999" font-size="11">PUBLIC REPOS</text>
    <text x="470" y="112" fill="#ffffff" font-size="28" font-weight="700">{stars}</text>
    <text x="470" y="134" fill="#999999" font-size="11">STARS</text>
    <text x="640" y="112" fill="#ffffff" font-size="28" font-weight="700">{followers}</text>
    <text x="640" y="134" fill="#999999" font-size="11">FOLLOWERS</text>
  </g>
  <line x1="34" y1="158" x2="826" y2="158" stroke="#333333"/>
  <text x="34" y="188" fill="#ffffff" font-family="Arial,sans-serif" font-size="14" font-weight="700">STREAK</text>
  <text x="34" y="222" fill="#ffffff" font-family="Arial,sans-serif" font-size="24" font-weight="700">{current} day{"s" if current != 1 else ""}</text>
  <text x="34" y="243" fill="#999999" font-family="Arial,sans-serif" font-size="11">CURRENT</text>
  <text x="200" y="222" fill="#ffffff" font-family="Arial,sans-serif" font-size="24" font-weight="700">{longest} day{"s" if longest != 1 else ""}</text>
  <text x="200" y="243" fill="#999999" font-family="Arial,sans-serif" font-size="11">LONGEST THIS YEAR</text>
  <path d="M470 232 C500 210 520 238 545 216 S590 230 616 202 S670 224 700 190 S760 210 826 174" fill="none" stroke="#777777" stroke-width="2"/>
  <circle cx="826" cy="174" r="4" fill="#ffffff"/>
  <line x1="34" y1="266" x2="826" y2="266" stroke="#333333"/>
  <text x="34" y="296" fill="#ffffff" font-family="Arial,sans-serif" font-size="14" font-weight="700">LANGUAGES ACROSS REPOSITORIES</text>
  <rect x="34" y="312" width="792" height="10" rx="5" fill="#333333"/>
  {"".join(f"  {b}" for b in bar)}
  <g font-family="Arial,sans-serif" font-size="11">
    {"".join(f"    {t}" for t in legend)}
    <text x="34" y="372" fill="#666666">{tail}</text>
  </g>
  <text x="34" y="406" fill="#555555" font-family="monospace" font-size="10">generated from github.com/{LOGIN} · {datetime.utcnow().strftime("%Y-%m-%d %H:%M")} UTC</text>
</svg>'''


def build_tech_stack(user):
    """Generate tech stack badges from aggregate languages."""
    langs = aggregate_languages(user["repositories"]["nodes"])
    # Map language -> badge info
    badge_map = {
        "JavaScript": ("JavaScript", "javascript", "#f7df1e"),
        "TypeScript": ("TypeScript", "typescript", "#3178c6"),
        "Python": ("Python", "python", "#3776ab"),
        "PHP": ("PHP", "php", "#777bb4"),
        "Dart": ("Dart", "dart", "#0175c2"),
        "Kotlin": ("Kotlin", "kotlin", "#7f52ff"),
        "Java": ("Java", "openjdk", "#ed8b00"),
        "Blade": ("Blade", "laravel", "#ff2d20"),
        "CSS": ("CSS", "css3", "#1572b6"),
        "HTML": ("HTML", "html5", "#e34f26"),
        "GLSL": ("GLSL", "shadertoy", "#ffffff"),
        "Go": ("Go", "go", "#00add8"),
        "Rust": ("Rust", "rust", "#dea584"),
        "C": ("C", "c", "#a8b9cc"),
        "C++": ("C++", "cplusplus", "#00599c"),
        "Shell": ("Shell", "gnubash", "#4eaa25"),
        "Lua": ("Lua", "lua", "#2c2d72"),
    }

    # Top 10 languages with badges
    items = []
    for name, pct in langs[:10]:
        label, logo, color = badge_map.get(name, (name, name.lower(), "#555555"))
        items.append({
            "label": label,
            "logo": logo,
            "color": color,
            "pct": pct,
        })

    # Generate two rows of 5 badges each using shields.io
    rows = []
    for i in range(0, len(items), 5):
        row = items[i:i+5]
        badges = "  ".join(
            f'<img src="https://img.shields.io/badge/{item["label"]}-111111?style=for-the-badge&logo={item["logo"]}&logoColor=ffffff" alt="{item["label"]}"/>'
            for item in row
        )
        rows.append(f'<p align="center">{badges}</p>')

    return f'''## Tech stack

<p align="center"><code>the tools behind the things I build</code></p>

{"".join(rows)}'''


def build_project_cards(repos):
    """Generate project cards for top repos."""
    top = top_repos(repos, 6)
    if not top:
        return ""

    cards = []
    for i, repo in enumerate(top):
        name = repo["name"]
        desc = repo["description"] or "No description"
        lang = repo["primaryLanguage"]["name"] if repo["primaryLanguage"] else "—"
        color = repo["primaryLanguage"]["color"] if repo["primaryLanguage"] else "#555555"
        stars = repo["stargazerCount"]
        forks = repo["forkCount"]
        url = repo["url"]

        # Truncate
        desc = desc[:80] + ("…" if len(desc) > 80 else "")
        lang = lang[:15]

        card = f'''<a href="{url}"><img src="https://github-readme-stats.vercel.app/api/pin/?username={LOGIN}&repo={name}&theme=tokyonight&show_owner=false&title_color=fff&text_color=bbb&icon_color=888&bg_color=111111" alt="{name}" width="49%"/></a>'''
        cards.append(card)

    # Arrange in pairs
    rows = []
    for i in range(0, len(cards), 2):
        pair = cards[i:i+2]
        rows.append(f'<p align="center">{"  ".join(pair)}</p>')

    return f'''## Featured projects

{"".join(rows)}'''


def update_readme(activity_svg, tech_stack_md, projects_md):
    """Replace dynamic sections in README.md."""
    content = README.read_text()

    # Replace activity panel alt text (keep the img tag, just update alt)
    import re
    content = re.sub(
        r'(<img src="\./assets/activity\.svg" alt=")[^"]*(" width="100%"/>)',
        rf'\1GitHub activity: updated {datetime.utcnow().strftime("%Y-%m-%d")}\2',
        content,
    )

    # Replace Tech stack section (from "## Tech stack" to next "## ")
    content = re.sub(
        r'## Tech stack\n\n.*?(?=\n## |\Z)',
        tech_stack_md + "\n",
        content,
        flags=re.DOTALL,
    )

    # Replace Featured projects section
    content = re.sub(
        r'## Featured projects\n\n.*?(?=\n## |\Z)',
        projects_md + "\n",
        content,
        flags=re.DOTALL,
    )

    README.write_text(content)


def main():
    if not TOKEN:
        raise SystemExit("GH_TOKEN or GITHUB_TOKEN required")

    print("Fetching GitHub data...")
    user = graphql(QUERY_USER, {"login": LOGIN})

    print("Building activity.svg...")
    activity = build_activity(user)
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "activity.svg").write_text(activity)

    print("Building tech stack...")
    tech_stack = build_tech_stack(user)

    print("Building project cards...")
    projects = build_project_cards(user["repositories"]["nodes"])

    print("Updating README.md...")
    update_readme(activity, tech_stack, projects)

    print("Done.")


if __name__ == "__main__":
    main()
