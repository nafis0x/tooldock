"""Finds text in a converted document."""

import re
import unicodedata

from tooldock.storage.cache import DocumentCache

NO_SPACES_BETWEEN_WORDS = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]"
)

SOME_WORDS = "No excerpt has all the words. These have some of them."
# Everyday English words. This must stay a general list and not follow our own test questions.
EVERYDAY_WORDS = """
    a an the this that these those there here
    i me my we us our you your he him his she her it its they them their s t
    am is are was were be been being do does did doing done have has had having
    can could would shall should
    what which who whom whose when where why how
    and or but nor if then than so as because while not
    of in on at to from for by with without about into onto over under between during through
    also just please tell show give find say
"""
FILLER = set(EVERYDAY_WORDS.split())


def find_excerpts(
    cache: DocumentCache, names: dict[int, str], query: str
) -> tuple[list[tuple[int, int]], str | None]:
    """Return (excerpt, document) IDs, best first, and a note if the search had to be loosened."""
    query = unicodedata.normalize("NFC", " ".join(query.split()))
    if NO_SPACES_BETWEEN_WORDS.search(query):
        return cache.match_letters(names, query), None
    words = _important_words(query)
    if words:
        quoted = [f'"{word}"' for word in words]
        found, used = cache.match_words(names, [" AND ".join(quoted), " OR ".join(quoted)])
        if found:
            return found, SOME_WORDS if used == 1 else None
    return cache.match_letters(names, query), None


def _important_words(query: str) -> list[str]:
    """Leave out words such as "what" and "the", which are in many excerpts but say nothing."""
    words = [word for word in re.split(r"[^\w]+", query) if word]
    # Capital letters are kept, as in IT, US, WHO or Appendix A.
    important = [word for word in words if word.isupper() or word.lower() not in FILLER]
    return list(dict.fromkeys(important or words))
