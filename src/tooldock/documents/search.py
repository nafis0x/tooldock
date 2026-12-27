"""Finds text in a converted document."""

import re
import unicodedata

from tooldock.storage.cache import DocumentCache

NO_SPACES_BETWEEN_WORDS = re.compile(
    "[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]"
)


def find_excerpts(
    cache: DocumentCache, document_id: int, query: str, skip: int, limit: int
) -> tuple[list[dict], str | None]:
    """Return matching excerpts, best first, and a note if the search had to be loosened."""
    query = unicodedata.normalize("NFC", " ".join(query.split()))
    if NO_SPACES_BETWEEN_WORDS.search(query):
        return cache.match_letters(document_id, query, skip, limit), None
    words = [word for word in re.split(r"[^\w]+", query) if word]
    if words:
        quoted = [f'"{word}"' for word in words]
        # Ask about the whole result, not this page, so paging never switches methods.
        if cache.match_words(document_id, " AND ".join(quoted), 0, 1):
            return cache.match_words(document_id, " AND ".join(quoted), skip, limit), None
        if len(words) > 1 and cache.match_words(document_id, " OR ".join(quoted), 0, 1):
            note = "No excerpt has all the words. These have some of them."
            return cache.match_words(document_id, " OR ".join(quoted), skip, limit), note
    return cache.match_letters(document_id, query, skip, limit), None
