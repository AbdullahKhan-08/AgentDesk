"""
In-process SSE fan-out.

NOTE: SSE works in one server process only. Multiple workers or processes
do not share these subscriber maps, so live dashboard updates will not
cross process boundaries.
"""

from __future__ import annotations

import logging
import queue

logger = logging.getLogger(__name__)

# conversation_id -> list of Queue
subscribers: dict = {}
# company_id -> list of Queue (company-scoped dashboard streams)
company_subscribers: dict = {}


def subscribe(conversation_id: int):
    """Subscribe a browser tab to one conversation's events."""
    q: queue.Queue = queue.Queue()
    if conversation_id not in subscribers:
        subscribers[conversation_id] = []
    subscribers[conversation_id].append(q)
    return q


def unsubscribe(conversation_id: int, q: queue.Queue) -> None:
    if conversation_id in subscribers:
        if q in subscribers[conversation_id]:
            subscribers[conversation_id].remove(q)
        if not subscribers[conversation_id]:
            del subscribers[conversation_id]


def subscribe_company(company_id: int):
    """Subscribe a company admin dashboard to that company's events only."""
    q: queue.Queue = queue.Queue()
    company_id = int(company_id)
    if company_id not in company_subscribers:
        company_subscribers[company_id] = []
    company_subscribers[company_id].append(q)
    return q


def unsubscribe_company(company_id: int, q: queue.Queue) -> None:
    company_id = int(company_id)
    if company_id in company_subscribers:
        if q in company_subscribers[company_id]:
            company_subscribers[company_id].remove(q)
        if not company_subscribers[company_id]:
            del company_subscribers[company_id]


def publish_company(company_id: int, event: dict) -> None:
    """Send an event only to subscribers of this company."""
    company_id = int(company_id)
    for q in list(company_subscribers.get(company_id, [])):
        q.put(event)


def publish(conversation_id: int, event: dict, company_id: int | None = None) -> None:
    """
    Publish to conversation subscribers, and to the company stream when
    company_id is known (looked up once if omitted).
    """
    for q in list(subscribers.get(conversation_id, [])):
        q.put(event)

    resolved_company_id = company_id
    if resolved_company_id is None:
        try:
            from support.models import Conversation

            resolved_company_id = (
                Conversation.objects.filter(pk=conversation_id)
                .values_list("company_id", flat=True)
                .first()
            )
        except Exception as exc:
            logger.error("SSE company lookup failed: %s", exc)
            resolved_company_id = None

    if resolved_company_id is not None:
        company_event = dict(event)
        company_event.setdefault("conversation_id", conversation_id)
        publish_company(resolved_company_id, company_event)


DONE = {"type": "DONE"}
