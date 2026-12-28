"""Generate a documentation page per public falconmedia GitHub repository."""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

ORG = "falconmedia"
API = "https://api.github.com"
ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MODULES = DOCS / "modules"
EXCLUDE = {"docs", ".github", "mage-os.nl"}
MIN_REPOS = 5
SITE = "https://docs.falconmedia.nl"

CATEGORIES = [
    ("hyva", "Hyvä"),
    ("theme", "Themes"),
    ("magento", "Magento 2 modules"),
    ("m2-", "Magento 2 modules"),
]
CATEGORY_ORDER = ["Magento 2 modules", "Hyvä", "Themes", "Tooling"]
CATEGORY_ICONS = {
    "Magento 2 modules": ":material-puzzle-outline:",
    "Hyvä": ":material-lightning-bolt-outline:",
    "Themes": ":material-palette-outline:",
    "Tooling": ":material-tools:",
}


def api(path):
    request = urllib.request.Request(API + path, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def list_repos():
    repos, page = [], 1
    while True:
        batch = api(f"/orgs/{ORG}/repos?type=public&per_page=100&page={page}")
        if not batch:
            return repos
        repos.extend(batch)
        page += 1


def category(name):
    for needle, label in CATEGORIES:
        if needle in name:
            return label
    return "Tooling"


ACRONYMS = {"csp", "sri", "moq", "qty", "ci", "cd", "seo", "pwa", "api"}
SPELLING = {"hyva": "Hyvä", "categorythumbs": "category thumbs", "mollie": "Mollie", "multisafepay": "MultiSafepay"}


def title(name):
    words = re.sub(r"^(magento2|m2)-", "", name).split("-")
    words = [w.upper() if w in ACRONYMS else SPELLING.get(w, w) for w in words]
    text = " ".join(words)
    return text[0].upper() + text[1:]


def find_parent(name, names):
    """Return the longest other repository name this one extends, e.g. x-checkout for x-checkout-mollie."""
    parents = [n for n in names if name.startswith(n + "-")]
    return max(parents, key=len) if parents else None


def redirect(old, new):
    """Write a static page that forwards the former URL of a module page."""
    target = MODULES / old
    target.mkdir(parents=True, exist_ok=True)
    url = f"/modules/{new}/"
    (target / "index.html").write_text(
        f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Page moved</title>\n'
        f'<link rel="canonical" href="{SITE}{url}">\n<meta http-equiv="refresh" content="0; url={url}">\n</head>\n'
        f'<body><p>This page moved to <a href="{url}">{SITE}{url}</a>.</p></body>\n</html>\n',
        "utf-8",
    )


def rewrite_links(markdown, repo, branch):
    blob = f"https://github.com/{ORG}/{repo}/blob/{branch}/"
    raw = f"https://raw.githubusercontent.com/{ORG}/{repo}/{branch}/"

    def absolute(url, base):
        if not url or url.startswith(("#", "http://", "https://", "mailto:", "data:", "//")):
            return url
        return urljoin(base, url)

    markdown = re.sub(r"(!\[[^\]]*\]\()([^)\s]+)", lambda m: m.group(1) + absolute(m.group(2), raw), markdown)
    markdown = re.sub(r"((?<!!)\[[^\]]*\]\()([^)\s]+)", lambda m: m.group(1) + absolute(m.group(2), blob), markdown)
    markdown = re.sub(r'(<img[^>]*\ssrc=")([^"]+)', lambda m: m.group(1) + absolute(m.group(2), raw), markdown)
    markdown = re.sub(r'(<source[^>]*\ssrcset=")([^"]+)', lambda m: m.group(1) + absolute(m.group(2), raw), markdown)
    markdown = re.sub(r'(<a[^>]*\shref=")([^"]+)', lambda m: m.group(1) + absolute(m.group(2), blob), markdown)
    return markdown


def convert_alerts(markdown):
    """Turn GitHub alert blockquotes into Material admonitions."""
    lines, out, i = markdown.split("\n"), [], 0
    while i < len(lines):
        match = re.match(r"^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", lines[i], re.I)
        if not match:
            out.append(lines[i])
            i += 1
            continue
        kind = {"important": "info", "caution": "danger"}.get(match.group(1).lower(), match.group(1).lower())
        out.append(f"!!! {kind}")
        i += 1
        while i < len(lines) and lines[i].startswith(">"):
            out.append("    " + re.sub(r"^>\s?", "", lines[i]))
            i += 1
        out.append("")
    return "\n".join(out)


def clean(markdown, repo, branch):
    markdown = re.sub(r"<!--.*?-->", "", markdown, flags=re.S)
    markdown = convert_alerts(markdown)
    markdown = rewrite_links(markdown, repo, branch)
    markdown = re.sub(r"^#\s+.*\n", "", markdown, count=1, flags=re.M)
    return markdown.strip() + "\n"


def summary(markdown):
    """Return the first prose paragraph of a README as plain text."""
    for block in re.split(r"\n\s*\n", markdown):
        if block.lstrip("\n").startswith(("    ", "\t")):
            continue
        text = block.strip()
        if not text or text.startswith(("#", "!", "<", "|", "```", "[![", "-", "*", ">")):
            continue
        text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"[`*_]", "", " ".join(text.split()))
        return text if len(text) <= 180 else text[:177].rsplit(" ", 1)[0] + "..."
    return None


def readme(repo):
    data = api(f"/repos/{ORG}/{repo}/readme")
    if not data:
        return None
    return base64.b64decode(data["content"]).decode("utf-8", "replace")


def composer_name(repo):
    data = api(f"/repos/{ORG}/{repo}/contents/composer.json")
    if not data:
        return None
    try:
        return json.loads(base64.b64decode(data["content"])).get("name")
    except ValueError:
        return None


def wiki_pages(repo):
    """Return (title, markdown) pairs from the repository wiki, if it has one."""
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", f"https://github.com/{ORG}/{repo}.wiki.git", tmp],
            capture_output=True,
        )
        if result.returncode != 0:
            return []
        pages = []
        for path in sorted(Path(tmp).glob("*.md"), key=lambda p: (p.stem.lower() != "home", p.stem)):
            if path.stem.startswith("_"):
                continue
            pages.append((path.stem.replace("-", " "), path.read_text("utf-8", "replace")))
        return pages


def page_header(repo, meta, parent=None, children=()):
    rows = [f"**Repository:** [github.com/{ORG}/{repo['name']}]({repo['html_url']})"]
    if meta["package"]:
        rows.append(f"**Composer:** `composer require {meta['package']}`")
    if repo.get("license") and repo["license"].get("spdx_id") not in (None, "NOASSERTION"):
        rows.append(f"**License:** {repo['license']['spdx_id']}")
    rows.append(f"**Last update:** {repo['pushed_at'][:10]}")
    if parent:
        rows.append(f"**Add-on for:** [{parent['meta']['title']}](../index.md)")
    if children:
        links = ", ".join(f"[{c['label']}]({c['slug']}/index.md)" for c in children)
        rows.append(f"**Add-ons:** {links}")
    intro = f"{repo['description']}\n\n" if repo.get("description") else ""
    return f"# {meta['title']}\n\n{intro}" + "  \n".join(rows) + "\n\n---\n\n"


def main():
    repos = [
        r for r in list_repos()
        if not r["archived"] and not r["fork"] and not r["private"] and r["name"] not in EXCLUDE
    ]
    if len(repos) < MIN_REPOS:
        sys.exit(f"Only {len(repos)} repositories returned by the GitHub API; refusing to build an empty site.")

    MODULES.mkdir(parents=True, exist_ok=True)
    for old in [*MODULES.glob("**/*.md"), *MODULES.glob("**/index.html")]:
        old.unlink()

    modules = {}
    for repo in sorted(repos, key=lambda r: title(r["name"]).lower()):
        body = readme(repo["name"])
        if body is None:
            continue
        meta = {"title": title(repo["name"]), "package": composer_name(repo["name"])}
        meta["summary"] = repo.get("description") or summary(body)
        modules[repo["name"]] = {
            "repo": repo, "meta": meta, "body": body, "category": category(repo["name"]), "children": [],
        }

    top = []
    for name, module in modules.items():
        # One level deep: an add-on of an add-on is listed under the main module as well.
        parent = find_parent(name, [n for n in modules if not find_parent(n, modules)])
        module["parent"] = modules.get(parent)
        module["slug"] = name[len(parent) + 1:] if parent else name
        module["path"] = f"{parent}/{module['slug']}" if parent else name
        module["label"] = title(module["slug"])
        if parent:
            modules[parent]["children"].append(module)
        else:
            top.append(module)

    for name, module in modules.items():
        write_module(name, module)
        if module["parent"]:
            redirect(name, module["path"])

    write_index(top)
    write_config(top)
    print(f"Generated {len(modules)} module pages.")


def write_module(name, module):
    """Write the README page and the wiki pages of one module."""
    branch = module["repo"]["default_branch"]
    target = MODULES / module["path"]
    target.mkdir(parents=True, exist_ok=True)
    header = page_header(module["repo"], module["meta"], module["parent"], module["children"])
    (target / "index.md").write_text(header + clean(module["body"], name, branch), "utf-8")
    module["wiki"] = []
    for page, text in wiki_pages(name):
        slug = re.sub(r"[^a-z0-9]+", "-", page.lower()).strip("-") or "page"
        if slug in ("home", "index"):
            slug, page = "wiki", "Wiki"
        (target / f"{slug}.md").write_text(f"# {page}\n\n" + clean(text, name, branch), "utf-8")
        module["wiki"].append((page, f"modules/{module['path']}/{slug}.md"))


def write_index(modules):
    parts = [(DOCS / "_home.md").read_text("utf-8")]
    for label in CATEGORY_ORDER:
        group = [m for m in modules if m["category"] == label]
        if not group:
            continue
        parts.append(f"\n## {label}\n\n<div class=\"grid cards\" markdown>\n")
        for m in group:
            description = (m["meta"]["summary"] or "Documentation and installation notes.").strip()
            if m["children"]:
                links = ", ".join(f"[{c['label']}](modules/{c['path']}/index.md)" for c in m["children"])
                description += f"\n\n    Add-ons: {links}"
            parts.append(
                f"-   {CATEGORY_ICONS[label]} **[{m['meta']['title']}](modules/{m['repo']['name']}/index.md)**\n\n"
                f"    ---\n\n    {description}\n"
            )
        parts.append("\n</div>\n")
    (DOCS / "index.md").write_text("\n".join(parts), "utf-8")


def nav_entry(module, label, indent):
    """Return the navigation lines of a module, with its wiki pages and add-ons nested below it."""
    pad = " " * indent
    index = f"modules/{module['path']}/index.md"
    if not module["wiki"] and not module["children"]:
        return [f"{pad}- {json.dumps(label)}: {index}"]
    lines = [f"{pad}- {json.dumps(label)}:", f"{pad}    - Overview: {index}"]
    lines += [f"{pad}    - {json.dumps(name)}: {path}" for name, path in module["wiki"]]
    for child in module["children"]:
        lines += nav_entry(child, child["label"], indent + 4)
    return lines


def write_config(modules):
    """Write mkdocs.yml with a navigation grouped by category on top of mkdocs.base.yml."""
    lines = ["# Generated by scripts/build_modules.py; edit mkdocs.base.yml instead.", "INHERIT: mkdocs.base.yml", "nav:", "  - Home: index.md"]
    for label in CATEGORY_ORDER:
        group = [m for m in modules if m["category"] == label]
        if not group:
            continue
        lines.append(f"  - {json.dumps(label)}:")
        for m in group:
            lines.extend(nav_entry(m, m["meta"]["title"], 6))
    (ROOT / "mkdocs.yml").write_text("\n".join(lines) + "\n", "utf-8")


if __name__ == "__main__":
    main()
