"""Escape HTML, then allow only a tiny markdown subset for agent replies."""

from __future__ import annotations

import html
import re

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_BULLET_RE = re.compile(r"^-\s+(.*)$")


def render_safe_markdown(text: str | None) -> str:
    """
    Escape all HTML first, then convert only **bold**, "- " bullets,
    and line breaks to HTML. Never trust raw HTML from the model or users.
    """
    if text is None:
        return ""
    escaped = html.escape(str(text), quote=True)
    lines = escaped.split("\n")
    parts: list[str] = []
    in_list = False

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            parts.append("</ul>")
            in_list = False

    for line in lines:
        bullet = _BULLET_RE.match(line)
        if bullet:
            if not in_list:
                parts.append('<ul class="mb-1 ps-3">')
                in_list = True
            item = _BOLD_RE.sub(r"<strong>\1</strong>", bullet.group(1))
            parts.append(f"<li>{item}</li>")
            continue

        close_list()
        if line == "":
            parts.append("<br>")
            continue
        converted = _BOLD_RE.sub(r"<strong>\1</strong>", line)
        parts.append(f'<div class="mb-1">{converted}</div>')

    close_list()
    return "".join(parts)
