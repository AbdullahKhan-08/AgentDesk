"""Template filter: escape HTML, then allow **bold**, "- " bullets, breaks."""

from django import template
from django.utils.safestring import mark_safe

from support.safe_markdown import render_safe_markdown

register = template.Library()


@register.filter(name="safe_markdown")
def safe_markdown_filter(value) -> str:
    return mark_safe(render_safe_markdown(value))
