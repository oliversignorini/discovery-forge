"""Citation resolution (design §5) — the measurable half of grounded chat.

Every factual claim the assistant makes is supposed to carry a ref id emitted
inline as `[wf:12]`. After a response completes, resolve those ref ids against
the ContextBundle.ref_map that produced the turn:

- a ref id present in the map resolves to a citation;
- a ref id absent from the map was never shown to the model — that is a
  hallucinated citation, dropped rather than stored, and logged so grounding
  failure is a measurable event instead of a vibe (design §5).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType

from assistant.context_builder import RefTarget
from assistant.models import ChatCitation, ChatMessage

logger = logging.getLogger(__name__)

REF_ID_PATTERN = re.compile(r"\[((?:[a-z_]+:\d+)(?::[a-z_]+:\d+)*)\]")


@dataclass
class ResolvedCitation:
    ref_id: str
    target: RefTarget


@dataclass
class CitationResolution:
    valid: list[ResolvedCitation] = field(default_factory=list)
    hallucinated_ref_ids: list[str] = field(default_factory=list)


def extract_ref_ids(text: str) -> list[str]:
    return REF_ID_PATTERN.findall(text)


def resolve_citations(text: str, ref_map: dict[str, RefTarget]) -> CitationResolution:
    result = CitationResolution()
    seen: set[str] = set()
    for ref_id in extract_ref_ids(text):
        if ref_id in seen:
            continue
        seen.add(ref_id)
        target = ref_map.get(ref_id)
        if target is None:
            result.hallucinated_ref_ids.append(ref_id)
            logger.warning("Hallucinated citation: ref id %r was never in the context window", ref_id)
        else:
            result.valid.append(ResolvedCitation(ref_id=ref_id, target=target))
    return result


def persist_citations(
    message: ChatMessage, text: str, ref_map: dict[str, RefTarget]
) -> CitationResolution:
    """Resolve and write ChatCitation rows for the valid refs. Hallucinated ref
    ids are never stored — resolve_citations already logged them."""
    result = resolve_citations(text, ref_map)
    content_type_cache: dict[str, ContentType] = {}

    for citation in result.valid:
        app_label, model = citation.target.content_type.split(".")
        cache_key = citation.target.content_type
        if cache_key not in content_type_cache:
            content_type_cache[cache_key] = ContentType.objects.get_by_natural_key(app_label, model)

        ChatCitation.objects.create(
            message=message,
            target_content_type=content_type_cache[cache_key],
            target_object_id=citation.target.object_id,
            ref_id=citation.ref_id,
            field_reference=citation.target.field or "",
        )

    return result
