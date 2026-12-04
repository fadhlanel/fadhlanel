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
    """Local pill badges: name + share, no third-party badge service."""
    pills, x, y = [], 34.0, 78.0
    for name, pct in langs:
        width = 26 + len(name) * 7.2 + 44
        if x + width > 826:
            x, y = 34.0, y + 44
        pills.append(
            '  <g><rect x="%d" y="%d" width="%d" height="34" rx="17" fill="#1a1a1a" '
            'stroke="#3d3d3d"/><text x="%d" y="%d" fill="#ffffff" font-family="Arial,'
            'Helvetica,sans-serif" font-size="12">%s</text>'
            '<text x="%d" y="%d" fill="#8a8a8a" font-family="Arial,Helvetica,sans-serif" '
            'font-size="11">%.1f%%</text></g>'
            % (round(x), round(y), round(width), round(x + 16), round(y + 22),
               html.escape(name), round(x + width - 46), round(y + 22), pct)
        )
        x += width + 12

    height = int(y) + 34 + 34
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" width="860" height="%d" role="img" '
        'aria-label="Tech stack: %s">' % (height, html.escape(", ".join(n for n, _ in langs))),
        '  <rect width="860" height="%d" rx="14" fill="#111111"/>' % height,
        '  <text x="34" y="42" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" font-size="18" font-weight="700">TECH STACK</text>',
        '  <text x="34" y="64" fill="#999999" font-family="Arial,Helvetica,sans-serif" font-size="12">languages and tools that actually appear in my repositories</text>',
        "\n".join(pills),
        "</svg>",
    ]) + "\n"


def wrap(text, limit, max_lines=2):
    """Word-wrap into at most max_lines lines of roughly `limit` glyphs."""
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if len(candidate) <= limit:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = word
            if len(lines) == max_lines:
                break
    if line and len(lines) < max_lines:
        lines.append(line)
    if not lines:
        return [text[:limit]]
    if len(" ".join(lines)) < len(text):
        lines[-1] = lines[-1][: limit - 1].rstrip() + "…"
    return lines


def build_project_cards(repos):
    """One local SVG per featured repo; returns list of (slug, repo, filename)."""
    cards = []
    for repo in repos:
        slug = re.sub(r"[^a-z0-9]+", "-", repo["name"].lower()).strip("-")
        primary = repo["primaryLanguage"]["name"] if repo["primaryLanguage"] else "—"
        name = repo["name"] if len(repo["name"]) <= 30 else repo["name"][:29] + "…"
        lines = wrap(repo["description"] or "No description yet.", 62)
        meta = "%s · %s · %s" % (
            primary.upper(),
            plural(repo["stargazerCount"], "star"),
            plural(repo["forkCount"], "fork"),
        )

        body = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="120" role="img" '
            'aria-label="%s">' % html.escape(repo["name"]),
            '  <rect width="400" height="120" rx="12" fill="#111111"/>',
            '  <rect x="0.5" y="0.5" width="399" height="119" rx="12" fill="none" stroke="#2e2e2e"/>',
            '  <text x="22" y="38" fill="#ffffff" font-family="Arial,Helvetica,sans-serif" '
            'font-size="15" font-weight="700">%s</text>' % html.escape(name),
            '  <text x="378" y="38" text-anchor="end" fill="#555555" '
            'font-family="monospace" font-size="12">-&gt;</text>',
        ]
        for index, line in enumerate(lines):
            body.append(
                '  <text x="22" y="%d" fill="#9a9a9a" font-family="Arial,Helvetica,sans-serif" '
                'font-size="11">%s</text>' % (62 + index * 15, html.escape(line))
            )
        body.append(
            '  <text x="22" y="%d" fill="#6f6f6f" font-family="monospace" font-size="10">%s</text>'
            % (112, html.escape(meta))
        )
        body.append("</svg>")

        (ASSETS / ("project-%s.svg" % slug)).write_text("\n".join(body) + "\n")
        cards.append((slug, repo, "project-%s.svg" % slug))
    return cards


def write_readme(tech_stack, projects):
    content = README.read_text()

    tech_block = (
        "## Tech stack\n\n"
        '<p align="center"><code>languages ranked by bytes across my public repositories</code></p>\n\n'
        '<p align="center">\n  <img src="./assets/tech-stack.svg" '
        'alt="Tech stack by language share" width="100%"/>\n</p>\n'
    )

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

    content = re.sub(r"## Tech stack\n.*?(?=\n## )", tech_block + "\n", content, flags=re.DOTALL)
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

    write_readme(langs, projects)
    print("synced: %d languages, %d projects" % (len(langs), len(projects)))


if __name__ == "__main__":
    main()
