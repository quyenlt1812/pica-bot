"""Turn a Zendesk Help Center article body (HTML) into clean Markdown."""

import re

from bs4 import BeautifulSoup
from markdownify import markdownify

EMBED_TAGS = ("iframe", "video")
HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")
JUNK_TAGS =("script", "style", "noscript", "form", "button", "nav", "aside")


def html_to_markdown(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")

    for tag in soup.find_all(JUNK_TAGS):
        tag.decompose()
    _drop_table_of_contents(soup)
    _replace_embeds_with_links(soup)
    _fix_textless_headings(soup)
    _merge_adjacent_emphasis(soup)
    _callout_tables_to_blockquotes(soup)

    markdown = markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["span", "div", "figure", "u"],
    )
    return _tidy(markdown)


def build_document(title: str, url: str, body_html: str) -> str:
    """Full file content. The 'Article URL:' line is what the assistant cites."""
    return f"# {title.strip()}\n\nArticle URL: {url}\n\n{html_to_markdown(body_html)}\n"


def _drop_table_of_contents(soup: BeautifulSoup) -> None:
    """Remove lists made only of in-page anchor links: navigation, not content."""
    for list_tag in soup.find_all(["ul", "ol"]):
        items = list_tag.find_all("li", recursive=False)
        if items and all(_is_anchor_only(item) for item in items):
            list_tag.decompose()


def _is_anchor_only(item) -> bool:
    links = item.find_all("a")
    if len(links) != 1 or not links[0].get("href", "").startswith("#"):
        return False
    return item.get_text(strip=True) == links[0].get_text(strip=True)


def _replace_embeds_with_links(soup: BeautifulSoup) -> None:
    """Markdown has no iframe/video, so keep the source as a plain link."""
    for tag in soup.find_all(EMBED_TAGS):
        source = tag.get("src") or (tag.find("source") or {}).get("src")
        if not source:
            tag.decompose()
            continue
        link = soup.new_tag("a", href=source)
        link.string = "Embedded video"
        paragraph = soup.new_tag("p")
        paragraph.append(link)
        tag.replace_with(paragraph)


def _fix_textless_headings(soup: BeautifulSoup) -> None:
    """A heading with no text is an empty '##' line; keep only its image, if any."""
    for heading in soup.find_all(HEADING_TAGS):
        if heading.get_text(strip=True):
            continue
        if heading.find("img"):
            heading.name = "p"
        else:
            heading.decompose()


def _merge_adjacent_emphasis(soup: BeautifulSoup) -> None:
    """<strong>a</strong><strong>b</strong> would render as '**a****b**'."""
    for tag in soup.find_all(["strong", "b", "em", "i"]):
        while getattr(tag.next_sibling, "name", None) == tag.name:
            sibling = tag.next_sibling
            tag.extend(list(sibling.contents))
            sibling.decompose()


def _callout_tables_to_blockquotes(soup: BeautifulSoup) -> None:
    """One-column tables are note/warning boxes, not tabular data."""
    for table in soup.find_all("table"):
        if table.find("table"):
            continue
        rows = table.find_all("tr")
        cells_per_row = [row.find_all(["td", "th"]) for row in rows]
        if not rows or any(len(cells) != 1 for cells in cells_per_row):
            continue
        quote = soup.new_tag("blockquote")
        for (cell,) in cells_per_row:
            cell.name = "p"
            quote.append(cell)
        table.replace_with(quote)


def _tidy(markdown: str) -> str:
    markdown = markdown.replace("\xa0", " ")
    lines = [line.rstrip() for line in markdown.splitlines()]
    markdown = "\n".join(lines)
    markdown = re.sub(r"\n{3,}", "\n\n", markdown)
    return markdown.strip()
