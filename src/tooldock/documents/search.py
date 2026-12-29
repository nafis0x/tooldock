"""Finds text in a converted document."""

import re
import unicodedata

from tooldock.storage.cache import DocumentCache

NO_SPACES_BETWEEN_WORDS = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]"
)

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
    cache: DocumentCache, document_id: int, query: str, skip: int, limit: int
) -> tuple[list[dict], str | None]:
    """Return matching excerpts, best first, and a note if the search had to be loosened."""
    query = unicodedata.normalize("NFC", " ".join(query.split()))
    if NO_SPACES_BETWEEN_WORDS.search(query):
        return cache.match_letters(document_id, query, skip, limit), None
    words = _important_words(query)
    if words:
        quoted = [f'"{word}"' for word in words]
        queries = [" AND ".join(quoted), " OR ".join(quoted)]
        rows, used = cache.match_words(document_id, queries, skip, limit)
        if used == 1:
            return rows, "No excerpt has all the words. These have some of them."
        if used == 0:
            return rows, None
    return cache.match_letters(document_id, query, skip, limit), None


def _important_words(query: str) -> list[str]:
    """Leave out words such as "what" and "the", which are in many excerpts but say nothing."""
    words = [word for word in re.split(r"[^\w]+", query) if word]
    # Capital letters are kept, as in IT, US, WHO or Appendix A.
    important = [word for word in words if word.isupper() or word.lower() not in FILLER]
    return list(dict.fromkeys(important or words))
