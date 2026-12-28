"""The docs hold together: every link and heading anchor resolves, every
page is in the README's index and the site's navigation, and every page
the code cites exists."""

import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).parents[2]
PAGES = sorted(REPO.glob("docs/*.md")) + [
    REPO / "README.md",
    REPO / "AGENTS.md",
    REPO / "client" / "README.md",
    REPO / "beholder" / "README.md",
]
LINK = re.compile(r"\]\(([^()\s]+)\)")


def anchors(path):
    """The page's heading anchors, spelled as GitHub spells them."""
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            title = line.lstrip("#").strip().lower().replace("`", "")
            found.add(re.sub(r"[^\w\- ]", "", title).replace(" ", "-"))
    return found


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(REPO).as_posix())
def test_every_link_resolves(page):
    broken = []
    for link in LINK.findall(page.read_text(encoding="utf-8")):
        if "://" in link:
            continue
        if link.startswith(".claude/") and not (REPO / ".claude").exists():
            continue  # the Linux test image carries no .claude
        name, _, anchor = link.partition("#")
        target = page.parent / name.partition("?")[0] if name else page
        if not target.exists() or (anchor and anchor not in anchors(target)):
            broken.append(link)
    assert not broken


def test_every_page_is_in_the_readme_and_the_site():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    site = (REPO / "mkdocs.yml").read_text(encoding="utf-8")
    names = [p.name for p in REPO.glob("docs/*.md") if p.name != "index.md"]
    missing = [n for n in names if f"(docs/{n})" not in readme or f": {n}" not in site]
    assert not missing


def test_every_page_the_code_cites_exists():
    cited = set()
    for folder in ("client", "scripts", "tools", "chat", "beholder"):
        for path in (REPO / folder).rglob("*.py"):
            cited |= set(
                re.findall(r"docs/([\w-]+\.md)", path.read_text(encoding="utf-8"))
            )
    assert not {name for name in cited if not (REPO / "docs" / name).exists()}
