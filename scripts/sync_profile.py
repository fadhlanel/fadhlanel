#!/usr/bin/env python3
"""Sync GitHub profile: fetch live data, regenerate every dynamic asset locally.

Static/hand-written (never touched): hero.svg, About me, Contact.
Dynamic (rewritten each run):     activity.svg, tech-stack.svg, project-*.svg, README.md

Stdlib only. Requires GH_TOKEN or GITHUB_TOKEN with read access to public data.
"""

import html
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

LOGIN = "fadhlanel"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
MAX_PROJECTS = 4

QUERY = """
query($login:String!){
  user(login:$login){
    followers{totalCount}
    repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC,orderBy:{field:UPDATED_AT,direction:DESC}){
      totalCount
      nodes{
        name
        description
        stargazerCount
        forkCount
        url
        primaryLanguage{name}
        languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
      }
    }
    contributionsCollection{
      contributionCalendar{
        weeks{contributionDays{date contributionCount}}
      }
    }
  }
}
"""

# Shields logo slugs for languages we will never render locally.
LOGO = {
    "JavaScript": "javascript",
    "TypeScript": "typescript",
    "Python": "python",
    "PHP": "php",
    "Dart": "dart",
    "Kotlin": "kotlin",
    "Java": "openjdk",
    "CSS": "css3",
    "HTML": "html5",
    "Shell": "gnubash",
    "Lua": "lua",
    "Go": "go",
    "Rust": "rust",
    "C": "c",
    "C++": "cplusplus",
    "Blade": "laravel",
    "GLSL": "opengl",
    "Dockerfile": "docker",
    "Nix": "nixos",
    "Smali": "android",
}


def graphql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/json",
            "User-Agent": LOGIN,
        },
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.load(res)
    if "errors" in payload:
        raise SystemExit("GraphQL error: " + json.dumps(payload["errors"]))
    return payload["data"]["user"]


def plural(count, word):
    return "%d %s%s" % (count, word, "" if count == 1 else "s")


def streaks(days):
    """Current streak (today may be empty yet) and longest run this year."""
    longest = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        longest = max(longest, run)

    seq = list(days)
    if seq and not seq[-1]["contributionCount"]:
        seq = seq[:-1]
    current = 0
    for day in reversed(seq):
        if not day["contributionCount"]:
            break
        current += 1
    return current, longest


def aggregate_languages(repos):
    sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
    total = sum(sizes.values()) or 1
    ranked = sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)
    return [(name, size / total * 100) for name, size in ranked]


def top_repos(repos, limit):
    """Starred/forked work first, then recent activity to fill the grid."""
    repos = [r for r in repos if r["name"].lower() != LOGIN]  # skip the profile repo itself
    ranked = sorted(repos, key=lambda r: (r["stargazerCount"], r["forkCount"]), reverse=True)
    picked, seen = [], set()
    for repo in ranked:
        if (repo["stargazerCount"] or repo["forkCount"]) and repo["name"] not in seen:
            seen.add(repo["name"])
            picked.append(repo)
    for repo in ranked:
        if len(picked) >= limit:
            break
        if repo["name"] not in seen:
            seen.add(repo["name"])
            picked.append(repo)
    return picked[:limit]


def build_activity(user):
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    year = days[-1]["date"][:4]
    days = [d for d in days if d["date"].startswith(year + "-")]

    contributions = sum(d["contributionCount"] for d in days)
    current, longest = streaks(days)
    repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    followers = user["followers"]["totalCount"]
    langs = aggregate_languages(user["repositories"]["nodes"])

    shades = ["#ffffff", "#c8c8c8", "#a0a0a0", "#787878", "#545454"]
    top, rest = langs[:5], langs[5:]

    bars, x = [], 34.0
    for (_, pct), shade in zip(top, shades):
        bars.append('<rect x="%d" y="312" width="%d" height="10" fill="%s"/>'
                    % (round(x), round(792 * pct / 100), shade))
        x += 792 * pct / 100

    legend, x = [], 34.0
    for (name, pct), shade in zip(top, shades):
        legend.append('<text x="%d" y="346" fill="%s">%s %.1f%%</text>'
                      % (round(x), shade, html.escape(name), pct))
        x += max(118, 26 + len(name) * 7.2)

    tail = " · ".join("%s %.1f%%" % (html.escape(n), p) for n, p in rest) or "—"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" width="860" height="430" role="img" '
        'aria-label="GitHub activity: %s this year, %s, %s, %s, current streak %s, '
        'longest streak %s, languages across repositories">'
        % (plural(contributions, "contribution"), plural(repos, "public repo"),
           plural(stars, "star"), plural(followers, "follower"),
           plural(current, "day"), plural(longest, "day")),
        '  <rect width="860" height="430" rx="14" fill="#111111"/>',
        '  <text x="34" y="40" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="18" font-weight="700">GITHUB ACTIVITY</text>',
        '  <text x="34" y="66" fill="#999999" font-family="Arial,Helvetica,sans-serif" font-size="12">A quiet record of things built, learned, and shared.</text>',
        '  <g font-family="Arial,Helvetica,sans-serif">',
        '    <text x="34" y="112" fill="#ffffff" font-size="28" font-weight="700">%d</text>' % contributions,
        '    <text x="34" y="134" fill="#999999" font-size="11">CONTRIBUTIONS THIS YEAR</text>',
        '    <text x="280" y="112" fill="#ffffff" font-size="28" font-weight="700">%d</text>' % repos,
        '    <text x="280" y="134" fill="#999999" font-size="11">PUBLIC REPOS</text>',
        '    <text x="470" y="112" fill="#ffffff" font-size="28" font-weight="700">%d</text>' % stars,
        '    <text x="470" y="134" fill="#999999" font-size="11">STARS</text>',
        '    <text x="640" y="112" fill="#ffffff" font-size="28" font-weight="700">%d</text>' % followers,
        '    <text x="640" y="134" fill="#999999" font-size="11">FOLLOWERS</text>',
        "  </g>",
        '  <line x1="34" y1="158" x2="826" y2="158" stroke="#333333"/>',
        '  <text x="34" y="188" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="14" font-weight="700">STREAK</text>',
        '  <text x="34" y="222" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="24" font-weight="700">%s</text>'
        % plural(current, "day"),
        '  <text x="34" y="243" fill="#999999" font-family="Arial,Helvetica,sans-serif" font-size="11">CURRENT</text>',
        '  <text x="200" y="222" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="24" font-weight="700">%s</text>'
        % plural(longest, "day"),
        '  <text x="200" y="243" fill="#999999" font-family="Arial,Helvetica,sans-serif" font-size="11">LONGEST THIS YEAR</text>',
        '  <path d="M470 232 C500 210 520 238 545 216 S590 230 616 202 S670 224 700 190 S760 210 826 174" fill="none" stroke="#777777" stroke-width="2"/>',
        '  <circle cx="826" cy="174" r="4" fill="#ffffff"/>',
        '  <line x1="34" y1="266" x2="826" y2="266" stroke="#333333"/>',
        '  <text x="34" y="296" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="14" font-weight="700">LANGUAGES ACROSS REPOSITORIES</text>',
        '  <rect x="34" y="312" width="792" height="10" rx="5" fill="#333333"/>',
        "  " + "\n  ".join(bars),
        '  <g font-family="Arial,Helvetica,sans-serif" font-size="11">',
        "    " + "\n    ".join(legend),
        '    <text x="34" y="372" fill="#666666">%s</text>' % tail,
        "  </g>",
        '  <text x="34" y="406" fill="#555555" font-family="monospace" font-size="10">generated from github.com/%s · %s</text>'
        % (LOGIN, stamp),
        "</svg>",
    ]) + "\n"


def build_tech_stack(langs):
    """Named icon badges with live language percentages."""
    rows = []
    for start in range(0, min(len(langs), 10), 5):
        badges = []
        for name, pct in langs[start:start + 5]:
            logo = LOGO.get(name, "code")
            label = urllib.parse.quote(name.replace('-', '--'))
            message = urllib.parse.quote("%.1f%%" % pct)
            badges.append(
                '<img src="https://img.shields.io/badge/%s-%s-111111?style=for-the-badge&logo=%s&logoColor=ffffff" alt="%s %.1f%%"/>'
                % (label, message, logo, html.escape(name), pct)
            )
        rows.append('<p align="center">%s</p>' % "  ".join(badges))
    return "## Tech stack\n\n<p align=\"center\"><code>languages ranked by bytes across my public repositories</code></p>\n\n" + "\n".join(rows) + "\n"


PROJECT_STYLES = {
    "unthinkingchess": (
        "UnThinkingChess", "Chess overlay with real-time move analysis powered by Stockfish.",
        "#ffb77e", "M4 21h16M6 18c0-5 6-5 6-10L6 12 3 9l6-6V1l5 3q6 2 5 14ZM9 6h.5",
    ),
    "our-shop": (
        "OurShop", "Point of sale with stock tracking, purchase records and receipt scanning.",
        "#65e3bc", "M3 10v10h18V10M2 8l2-5h16l2 5a3.33 3.33 0 0 1-6.67 0 3.33 3.33 0 0 1-6.66 0A3.33 3.33 0 0 1 2 8ZM9 20v-6h6v6",
    ),
    "website-discord-account-management-system": (
        "GUILD // OPS", "Dashboard for managing Discord account inventory and sales.",
        "#bbabff", "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    ),
    "rest-api-perpustakaan": (
        "SIPUSTAKA", "REST API for managing a library catalog and tracking book loans.",
        "#83c8ff", "M12 6Q7 3 2 4v15q5-1 10 2 5-3 10-2V4q-5-1-10 2v15",
    ),
}


def build_project_cards(repos):
    import textwrap

    cards = []
    for repo in repos:
        slug = re.sub(r"[^a-z0-9]+", "-", repo["name"].lower()).strip("-")
        primary = (repo["primaryLanguage"] or {}).get("name", "Code")
        title, summary, accent, icon = PROJECT_STYLES.get(slug, (
            repo["name"], repo["description"] or f"Explore this {primary} project on GitHub.",
            "#a8cbff", "M8 6l-6 6 6 6M16 6l6 6-6 6M14 3l-4 18",
        ))
        lines = textwrap.wrap(summary, width=44, max_lines=2, placeholder="…")
        description = "".join(
            f'<text x="22" y="{86 + i * 19}">{html.escape(line)}</text>'
            for i, line in enumerate(lines)
        )
        if len(title) > 22:
            title = title[:21] + "…"
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="166" viewBox="0 0 420 166" role="img" aria-label="{html.escape(repo['name'] + ': ' + summary)}">
  <defs>
    <radialGradient id="glow" cx="0" cy="0" r="1" gradientTransform="scale(.78 1)">
      <stop stop-color="{accent}" stop-opacity=".12"/>
      <stop offset="1" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="420" height="166" rx="16" fill="#101216"/>
  <rect x=".5" y=".5" width="419" height="165" rx="15.5" fill="url(#glow)" stroke="#30343b"/>
  <rect x="22" y="19" width="42" height="42" rx="12" fill="{accent}" fill-opacity=".1" stroke="{accent}" stroke-opacity=".26"/>
  <g fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <path transform="translate(31 28)" stroke="{accent}" d="{icon}"/>
    <path stroke="#bbc1cc" d="M382 47l14-14m-13 0h13v13"/>
  </g>
  <g font-family="Arial, Helvetica, sans-serif">
    <text x="78" y="47" fill="#f8f9fc" font-size="21" font-weight="700">{html.escape(title)}</text>
    <g fill="#c1c7d0" font-size="14">{description}</g>
    <path d="M22 121h376" stroke="#2b3038"/>
    <circle cx="27" cy="144" r="4.5" fill="{accent}"/>
    <text x="40" y="148" font-size="13" font-weight="bold" fill="{accent}">{html.escape(primary)}</text>
    <g fill="none" stroke="#a6afbd" stroke-width="1.5" stroke-linejoin="round">
      <path d="M300 136l2.5 5 5.5.8-4 4 .9 5.4-4.9-2.6-4.9 2.6.9-5.4-4-4 5.5-.8Z"/>
      <path d="M356 141v2l5 3 5-3v-2m-5 5v2"/>
      <circle cx="356" cy="139" r="2"/><circle cx="366" cy="139" r="2"/><circle cx="361" cy="150" r="2"/>
    </g>
    <g fill="#c1c7d0" font-size="13">
      <text x="315" y="148">{repo['stargazerCount']}</text>
      <text x="375" y="148">{repo['forkCount']}</text>
    </g>
  </g>
</svg>
"""
        filename = f"project-{slug}.svg"
        (ASSETS / filename).write_text(svg)
        cards.append((slug, repo, filename))
    return cards


def write_readme(tech_stack_md, projects):
    content = README.read_text()

    # tech_stack_md already includes the "## Tech stack\n\n" header
    content = re.sub(r"## Tech stack\n.*?(?=\n## )", tech_stack_md + "\n", content, flags=re.DOTALL)

    cards = [
        '  <a href="%s"><img src="./assets/%s" alt="%s" width="49%%"/></a>'
        % (repo["url"], filename, html.escape(repo["name"]))
        for _, repo, filename in projects
    ]
    rows = []
    for i in range(0, len(cards), 2):
        rows.append('<p align="center">\n%s\n</p>\n' % "\n".join(cards[i:i + 2]))
    project_block = (
        "## Featured projects\n\n"
        '<p align="center"><code>most starred and most forked public work</code></p>\n\n'
        + "".join(rows)
    )

    content = re.sub(r"## Featured projects\n.*?(?=\n## )", project_block + "\n", content, flags=re.DOTALL)
    README.write_text(content)


def main():
    if not TOKEN:
        raise SystemExit("GH_TOKEN or GITHUB_TOKEN required")

    user = graphql(QUERY, {"login": LOGIN})
    langs = aggregate_languages(user["repositories"]["nodes"])
    ASSETS.mkdir(exist_ok=True)

    (ASSETS / "activity.svg").write_text(build_activity(user))
    (ASSETS / "tech-stack.svg").write_text(build_tech_stack(langs))

    # Drop stale project cards so renames never leave orphans behind.
    for old in ASSETS.glob("project-*.svg"):
        old.unlink()
    projects = build_project_cards(top_repos(user["repositories"]["nodes"], MAX_PROJECTS))

    write_readme(build_tech_stack(langs), projects)
    print("synced: %d languages, %d projects" % (len(langs), len(projects)))


if __name__ == "__main__":
    main()
