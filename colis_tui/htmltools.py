from __future__ import annotations

import html
import re
from html.parser import HTMLParser


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(html.unescape(" ".join("".join(self._cell).split())))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def table_rows(page: str) -> list[list[str]]:
    parser = _TableParser()
    parser.feed(page)
    return parser.rows


def strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    return html.unescape(" ".join(text.split()))


def hidden_field(page: str, name: str) -> str:
    m = re.search(
        r'<input[^>]*name="' + re.escape(name) + r'"[^>]*value="([^"]*)"',
        page,
    )
    if m:
        return html.unescape(m.group(1))
    m = re.search(
        r'<input[^>]*value="([^"]*)"[^>]*name="' + re.escape(name) + r'"',
        page,
    )
    return html.unescape(m.group(1)) if m else ""
