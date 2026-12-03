"""Suppress duplicate stories before anything is scored.

Three rules, each targeting a specific way Reuters repeats itself:

  brief_twin      a `BRIEF-` or `RPT-` headline whose body is the same story as a
                  full headline already accepted
  cjk_translation a CJK headline carrying the same subject codes as an English
                  story, which is the same wire copy in another language
  near_duplicate  the same code set and an almost identical headline within
                  fifteen minutes, which is a correction or a re-issue

Suppression is recorded, never silent. A suppressed story keeps its id and points
at the survivor, so the report can say how many were dropped and why.

Similarity is `difflib.SequenceMatcher` over normalised text for the two rules
that compare headlines. The translation rule cannot use it: an English headline
and its Chinese translation share almost no characters, so a headline ratio
across scripts is near zero and a threshold on it could never fire. That rule is
therefore decided on code-set overlap, and `similarity` records the Jaccard
overlap of the two code sets, which is 1.0 for identical sets. The field means
"the evidence that fired the rule", not always "headline ratio".

What this module does not do: it does not score, route or store.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from datetime import timedelta

from .ingest import Story

PREFIXES = ("BRIEF-", "RPT-")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
NEAR_DUPLICATE_WINDOW = timedelta(minutes=15)

BRIEF_THRESHOLD = 0.90
NEAR_THRESHOLD = 0.95
# A translation is recognised by its codes, not its letters. Requiring a decent
# code set keeps generic single-topic codes from pairing unrelated stories.
CJK_MIN_CODES = 3
CJK_WINDOW = timedelta(hours=2)


@dataclass(frozen=True)
class Suppression:
    """One story dropped, and the story it was dropped in favour of."""

    story_id: str
    survivor_id: str
    rule: str
    similarity: float


def is_prefixed(headline: str) -> bool:
    upper = headline.strip().upper()
    return any(upper.startswith(prefix) for prefix in PREFIXES)


def has_cjk(text: str) -> bool:
    return bool(CJK.search(text))


def normalise(headline: str) -> str:
    """Lowercase, strip a BRIEF-/RPT- prefix, collapse whitespace."""
    text = headline.strip()
    for prefix in PREFIXES:
        if text.upper().startswith(prefix):
            text = text[len(prefix) :].strip()
            break
    return " ".join(text.lower().split())


def similarity(left: str, right: str) -> float:
    return difflib.SequenceMatcher(None, normalise(left), normalise(right)).ratio()


def _best_match(
    story: Story,
    survivors: list[Story],
    codes: dict[str, set[str]],
    threshold: float,
    predicate: object,
) -> tuple[Story, float] | None:
    """Highest-similarity survivor that satisfies `predicate`, ties broken by id."""
    best: tuple[Story, float] | None = None
    own_codes = codes.get(story.story_id, set())
    for candidate in survivors:
        if candidate.story_id == story.story_id:
            continue
        if not predicate(story, candidate, own_codes, codes.get(candidate.story_id, set())):
            continue
        score = similarity(story.headline, candidate.headline)
        if score < threshold:
            continue
        if best is None or score > best[1] or (score == best[1] and candidate.story_id < best[0].story_id):
            best = (candidate, score)
    return best


def _prefixed_twin(story: Story, candidate: Story, own: set[str], theirs: set[str]) -> bool:
    return is_prefixed(story.headline) and not is_prefixed(candidate.headline)


def _code_overlap(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _cjk_match(
    story: Story, survivors: list[Story], codes: dict[str, set[str]]
) -> tuple[Story, float] | None:
    """An English story carrying exactly the same codes, close in time.

    Headline similarity is not used and cannot be: the two headlines are in
    different scripts. The earliest qualifying survivor wins, so the choice does
    not depend on dictionary order.
    """
    own = codes.get(story.story_id, set())
    if len(own) < CJK_MIN_CODES:
        return None
    candidates = [
        candidate
        for candidate in survivors
        if not has_cjk(candidate.headline)
        and codes.get(candidate.story_id, set()) == own
        and abs(story.published_at - candidate.published_at) <= CJK_WINDOW
    ]
    if not candidates:
        return None
    survivor = min(candidates, key=lambda item: (item.published_at, item.story_id))
    return survivor, round(_code_overlap(own, codes.get(survivor.story_id, set())), 4)


def _near_duplicate(story: Story, candidate: Story, own: set[str], theirs: set[str]) -> bool:
    if not own or own != theirs:
        return False
    return abs(story.published_at - candidate.published_at) <= NEAR_DUPLICATE_WINDOW


def dedupe(
    stories: list[Story], subject_codes: dict[str, set[str]]
) -> tuple[list[Story], list[Suppression]]:
    """Split stories into survivors and suppressions, in published order.

    `stories` must already be sorted by (published_at, story_id); the earliest
    story of a cluster survives, which is the one a reader would have seen first.
    """
    survivors: list[Story] = []
    suppressions: list[Suppression] = []

    for story in stories:
        match: tuple[Story, float] | None = None
        rule = ""

        if is_prefixed(story.headline):
            match = _best_match(story, survivors, subject_codes, BRIEF_THRESHOLD, _prefixed_twin)
            rule = "brief_twin"
        if match is None and has_cjk(story.headline):
            match = _cjk_match(story, survivors, subject_codes)
            rule = "cjk_translation"
        if match is None:
            match = _best_match(story, survivors, subject_codes, NEAR_THRESHOLD, _near_duplicate)
            rule = "near_duplicate"

        if match is None:
            survivors.append(story)
            continue

        survivor, score = match
        suppressions.append(
            Suppression(
                story_id=story.story_id,
                survivor_id=survivor.story_id,
                rule=rule,
                similarity=round(score, 4),
            )
        )

    return survivors, suppressions
