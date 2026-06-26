"""
exam_app/core_engine/answer_preprocessor.py

PHASE B — Answer Preprocessing Module.

Before we can compare a student's answer against expected keywords, we
need to break it into the same kind of clean, normalised tokens that
knowledge_bank.py uses for the corpus. Using the SAME pipeline on both
sides (corpus keywords AND student answers) is essential — if one side
is lemmatised and the other isn't, "react" and "reaction" would never
match even though they mean the same thing here.

This module deliberately mirrors knowledge_bank.py's tokenisation
logic so the two halves of the system stay consistent.
"""

import re
import string
from typing import Set, List

try:
    import nltk
    from nltk.tokenize import word_tokenize
    from nltk.corpus import stopwords
    from nltk.stem import WordNetLemmatizer

    _STOP_WORDS  = set(stopwords.words('english'))
    _LEMMATIZER  = WordNetLemmatizer()
    _NLTK_AVAILABLE = True
except ImportError:
    _NLTK_AVAILABLE = False
    _STOP_WORDS = set()
    _LEMMATIZER = None

_STOPS_AND_PUNCT = _STOP_WORDS | set(string.punctuation)


def tokenize_answer(text: str) -> List[str]:
    """
    Split raw answer text into lowercase word tokens.
    Falls back to a regex word-splitter if NLTK isn't available.
    """
    if not text:
        return []
    if _NLTK_AVAILABLE:
        return word_tokenize(text.lower())
    return re.findall(r"\b[a-z][a-z\-]{2,}\b", text.lower())


def lemmatize_token(token: str) -> str:
    """Reduce a single token to its dictionary root form."""
    if _NLTK_AVAILABLE and _LEMMATIZER:
        return _LEMMATIZER.lemmatize(token)
    return token


def clean_answer_text(text: str) -> Set[str]:
    """
    Full preprocessing pipeline for one student answer chunk.

    Steps:
      1. Tokenise into words
      2. Lowercase (handled in tokenize_answer)
      3. Lemmatise each token to its root form
      4. Remove stopwords and punctuation
      5. Remove very short tokens (likely noise, e.g. "a", "an")

    Args:
        text: raw answer text (one student's response to one question,
              or the whole PDF if using global fallback mode)

    Returns:
        A set of clean, normalised word tokens ready for keyword
        matching. Using a set (not a list) because we only care
        WHETHER a concept was mentioned, not how many times.
    """
    if not text:
        return set()

    tokens     = tokenize_answer(text)
    lemmatised = [lemmatize_token(t) for t in tokens]
    cleaned    = {
        t for t in lemmatised
        if t not in _STOPS_AND_PUNCT and len(t) >= 3 and t.isalpha()
    }
    return cleaned


def word_count(text: str) -> int:
    """
    Count words in raw answer text (before cleaning) — used for the
    length heuristic in keyword_evaluator.py. Counts raw words, not
    cleaned tokens, because we want to measure actual writing effort
    including connecting words, not just keyword density.
    """
    if not text:
        return 0
    return len(text.split())
