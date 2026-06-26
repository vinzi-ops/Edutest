"""
exam_app/core_engine/distractors.py

Distractor Generator.
Produces context-aware wrong options for MCQ questions using:
  1. WordNet antonyms and hypernyms (via NLTK)
  2. Same-topic keyword pool (contextual distractors)
  3. Morphological mutations (prefix/suffix confusion)
  4. Category-level plausible alternates

No AI API is used. All logic is rule-based and corpus-driven.

Phase 2 hook:
  Subclass `DistractorGenerator` and override `generate()` to plug in
  a semantic similarity model (e.g., sentence-transformers locally).
"""

import random
import string
from typing import List, Optional

# ---------------------------------------------------------------------------
# Optional NLTK WordNet
# ---------------------------------------------------------------------------
try:
    from nltk.corpus import wordnet as wn
    _WN_AVAILABLE = True
except ImportError:
    _WN_AVAILABLE = False


# ---------------------------------------------------------------------------
# Common prefix/suffix pools for morphological distractors
# ---------------------------------------------------------------------------
_PREFIXES = ['un', 'dis', 'non', 'anti', 'de', 'mis', 'over', 'under', 'pre', 'post']
_SUFFIXES = ['tion', 'ism', 'ity', 'ness', 'ment', 'ance', 'ence', 'er', 'or', 'ist']

# ---------------------------------------------------------------------------
# Generic plausible-but-wrong answer pool for fallback
# ---------------------------------------------------------------------------
_GENERIC_DISTRACTORS = [
    "It has no defined role in this context",
    "It only applies under extreme conditions",
    "It was disproven in the 20th century",
    "It is a theoretical concept with no practical application",
    "It functions identically to its complementary process",
    "None of the above is correct",
    "All of the above are equally valid",
    "It depends entirely on external environmental factors",
]


class DistractorGenerator:
    """
    Generates three plausible but incorrect MCQ options for a given
    correct answer and keyword pool.

    Strategy (in priority order):
      1. WordNet antonyms / near-synonyms (most linguistically valid)
      2. Keywords from the same topic corpus (contextually plausible)
      3. Morphological variants of the correct answer (surface confusion)
      4. Generic fallback pool
    """

    def __init__(self, topic_keywords: Optional[List[str]] = None):
        """
        Args:
            topic_keywords: list of keywords from the same topic,
                            used as a pool for contextual distractors.
        """
        self._topic_pool = topic_keywords or []

    # ------------------------------------------------------------------
    # WordNet strategies
    # ------------------------------------------------------------------

    def _wordnet_distractors(self, correct_answer: str) -> List[str]:
        """Extract antonyms and co-hyponyms from WordNet."""
        if not _WN_AVAILABLE:
            return []

        results = set()
        word    = correct_answer.replace(' ', '_').lower()

        for synset in wn.synsets(word)[:3]:
            # Antonyms
            for lemma in synset.lemmas():
                for ant in lemma.antonyms():
                    results.add(ant.name().replace('_', ' ').title())

            # Co-hyponyms: siblings under the same hypernym
            for hypernym in synset.hypernyms()[:2]:
                for hypo in hypernym.hyponyms()[:5]:
                    for lemma in hypo.lemmas()[:1]:
                        candidate = lemma.name().replace('_', ' ').title()
                        if candidate.lower() != correct_answer.lower():
                            results.add(candidate)

        return list(results)[:6]

    # ------------------------------------------------------------------
    # Corpus-pool strategy
    # ------------------------------------------------------------------

    def _corpus_distractors(self, correct_answer: str,
                             n: int = 4) -> List[str]:
        """
        Pick keywords from the same topic pool that are
        not the correct answer.
        """
        pool = [
            kw.replace('_', ' ').title()
            for kw in self._topic_pool
            if kw.lower() != correct_answer.lower()
        ]
        random.shuffle(pool)
        return pool[:n]

    # ------------------------------------------------------------------
    # Morphological mutation strategy
    # ------------------------------------------------------------------

    def _morph_distractors(self, correct_answer: str) -> List[str]:
        """
        Produce surface-level variants by adding prefixes/suffixes.
        These are plausible to confused students.
        """
        word = correct_answer.split()[-1]  # operate on last word
        results = []

        for prefix in random.sample(_PREFIXES, min(2, len(_PREFIXES))):
            results.append(f"{prefix}{word}".title())

        for suffix in random.sample(_SUFFIXES, min(2, len(_SUFFIXES))):
            base = word.rstrip('e').rstrip('y') if len(word) > 4 else word
            results.append(f"{base}{suffix}".title())

        return results[:3]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, correct_answer: str, n: int = 3) -> List[str]:
        """
        Generate `n` unique distractors for the given correct_answer.
        Uses a priority cascade and deduplicates results.

        Args:
            correct_answer: the keyword that is the correct MCQ option.
            n: number of distractors required (default 3).

        Returns:
            List of distractor strings (never equal to correct_answer).
        """
        candidates: List[str] = []
        seen                  = {correct_answer.lower()}

        def _add(new_items: List[str]):
            for item in new_items:
                clean = item.strip()
                if clean and clean.lower() not in seen:
                    seen.add(clean.lower())
                    candidates.append(clean)

        # Priority 1: WordNet
        _add(self._wordnet_distractors(correct_answer))

        # Priority 2: Corpus keywords from the same topic
        if len(candidates) < n:
            _add(self._corpus_distractors(correct_answer, n=n * 2))

        # Priority 3: Morphological variants
        if len(candidates) < n:
            _add(self._morph_distractors(correct_answer))

        # Priority 4: Generic fallback
        if len(candidates) < n:
            _add(random.sample(_GENERIC_DISTRACTORS,
                               min(n - len(candidates), len(_GENERIC_DISTRACTORS))))

        return candidates[:n]

    def build_options(self, correct_answer: str) -> List[str]:
        """
        Return a shuffled list of 4 options: 1 correct + 3 distractors.
        The correct answer's index is also returned.

        Returns:
            (options_list, correct_index)
        """
        distractors = self.generate(correct_answer, n=3)
        # Ensure we have 3 unique distractors
        while len(distractors) < 3:
            distractors.append(random.choice(_GENERIC_DISTRACTORS))

        all_options = [correct_answer.replace('_', ' ').title()] + distractors[:3]
        random.shuffle(all_options)
        correct_index = next(
            i for i, opt in enumerate(all_options)
            if opt.lower() == correct_answer.replace('_', ' ').lower()
              or opt.lower() == correct_answer.replace('_', ' ').title().lower()
        )
        return all_options, correct_index
