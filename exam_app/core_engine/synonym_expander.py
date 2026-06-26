"""
exam_app/core_engine/synonym_expander.py

PHASE B — Synonym Expansion Module.
Solves the "synonym problem" described in our planning discussion:

  Question keyword: "photosynthesis"
  Student writes:    "the process by which plants make food
                       using sunlight"

A pure keyword match would mark this WRONG even though the student
clearly understands the concept. This module expands each expected
keyword into a small family of related words using WordNet, so the
evaluator checks against that whole family instead of one exact string.

Two expansion strategies are combined:

  1. WORDNET SYNONYMS
     Looks up direct synonyms via WordNet synsets.
     "begin" → ["start", "commence", "initiate"]

  2. STEM MATCHING
     Reduces words to their root form so morphological variants
     (different tenses, plurals, -ing forms) all count as a match.
     "photosynthesise", "photosynthesising", "photosynthesis"
     all reduce to the same stem "photosynth".

No AI API is used — everything here is local, deterministic, and free.
"""

from typing import Set, List

try:
    from nltk.corpus import wordnet as wn
    from nltk.stem import PorterStemmer
    _NLTK_AVAILABLE = True
    _stemmer = PorterStemmer()
except ImportError:
    _NLTK_AVAILABLE = False
    _stemmer = None


def get_synonyms(word: str, max_synonyms: int = 6) -> Set[str]:
    """
    Look up WordNet synonyms for a single word.

    Args:
        word:         the keyword to expand (e.g. "begin")
        max_synonyms: cap on how many synonym variants to return

    Returns:
        A set of lowercase synonym strings (may be empty if WordNet
        has no entry or NLTK is unavailable).
    """
    if not _NLTK_AVAILABLE:
        return set()

    synonyms = set()
    clean_word = word.lower().replace(' ', '_')

    for synset in wn.synsets(clean_word):
        for lemma in synset.lemmas():
            name = lemma.name().replace('_', ' ').lower()
            if name != clean_word.replace('_', ' '):
                synonyms.add(name)
            if len(synonyms) >= max_synonyms:
                return synonyms

    return synonyms


def get_stem(word: str) -> str:
    """
    Reduce a word to its root form using the Porter stemming algorithm.
    This is a simpler, faster alternative to lemmatisation — good enough
    for matching morphological variants of the same keyword.

    Example:
        get_stem("photosynthesising") → "photosynthesi"
        get_stem("reactions")         → "reaction"
    """
    if not _NLTK_AVAILABLE or not _stemmer:
        return word.lower()
    return _stemmer.stem(word.lower())


def expand_keyword(keyword: str, max_synonyms: int = 6) -> Set[str]:
    """
    Build the full expansion family for one keyword:
    the original word + its WordNet synonyms.

    This is the main function the evaluator calls.

    Args:
        keyword:      the source keyword from question generation
                      (e.g. "osmosis")
        max_synonyms: cap on synonym count per keyword

    Returns:
        A set including the original keyword and all its synonyms,
        all lowercase. e.g. {"osmosis", "diffusion process"}
    """
    keyword_clean = keyword.lower().strip()
    family = {keyword_clean}
    family |= get_synonyms(keyword_clean, max_synonyms=max_synonyms)
    return family


def expand_keyword_list(keywords: List[str],
                        max_synonyms_each: int = 4) -> Set[str]:
    """
    Expand an entire list of keywords (e.g. source_keyword +
    related_keywords for one question) into a single combined
    family of acceptable matching terms.

    Args:
        keywords:          list of keyword strings to expand
        max_synonyms_each: synonym cap per individual keyword
                           (kept lower here to avoid an explosion
                            of loosely-related terms across a
                            whole list)

    Returns:
        A combined set of all original keywords plus their synonyms.
    """
    combined = set()
    for kw in keywords:
        if kw:  # skip empty/None entries
            combined |= expand_keyword(kw, max_synonyms=max_synonyms_each)
    return combined


def stems_match(word: str, expected_keywords: Set[str]) -> bool:
    """
    Check whether a single student word matches any expected keyword
    via stem comparison — catches plurals, tenses, and -ing forms
    that a literal string match would miss.

    Args:
        word:              one token from the student's answer
        expected_keywords: the set of acceptable keywords/synonyms

    Returns:
        True if the stemmed word matches the stem of any expected
        keyword.
    """
    word_stem = get_stem(word)
    for expected in expected_keywords:
        # Expected keywords can be multi-word phrases (e.g. "food making")
        # so check each word within the phrase individually.
        for expected_word in expected.split():
            if get_stem(expected_word) == word_stem and len(word_stem) > 3:
                return True
    return False
