"""
distractors.py
──────────────
Generates context-aware, plausible wrong options (distractors) for MCQ questions.

Strategy (layered, no external APIs):
  1. Same-topic distractor: keywords from the same topic that are NOT the answer.
  2. Cross-topic distractor: top keywords from OTHER topics in the same subject.
  3. Semantic neighbour fallback: simple character-distance (Levenshtein) to find
     visually similar but different terms (catches student confusion errors).
  4. Generic academic fallback pool: curated list of plausible academic terms
     used only when the above layers can't produce enough unique distractors.

The module deliberately avoids WordNet to remain dependency-free; Phase 2 can
replace layer 3 with proper word-vector cosine-similarity (e.g. gensim/spaCy).

Phase 2 hook:
    class SemanticDistractorStrategy(DistractorStrategy):
        def generate(self, correct, topic, all_topics, n): ...
        # uses gensim Word2Vec / spaCy embeddings
"""

import random
import re
from abc import ABC, abstractmethod
from typing import List, Optional
from exam_engine.core.knowledge_bank import TopicData


# ─── Fallback pool (used when corpus is thin) ────────────────────────────────
GENERIC_FALLBACK_POOL = [
    "osmosis", "diffusion", "mitosis", "meiosis", "catalyst",
    "oxidation", "reduction", "hydrolysis", "polymerization",
    "equilibrium", "resonance", "isotope", "allotrope",
    "conductor", "insulator", "semiconductor", "electrode",
    "amplitude", "frequency", "wavelength", "momentum",
    "entropy", "enthalpy", "kinetics", "potential",
    "gradient", "vector", "scalar", "matrix",
    "derivative", "integral", "logarithm", "polynomial",
    "chromosome", "ribosome", "mitochondria", "chloroplast",
    "antibody", "antigen", "hormone", "enzyme",
]


# ─── Abstract Strategy (Phase 2 extension point) ─────────────────────────────
class DistractorStrategy(ABC):
    """
    Abstract base for distractor generation strategies.
    Subclass this in Phase 2 to inject AI-based semantic similarity.
    """

    @abstractmethod
    def generate(
        self,
        correct_answer: str,
        source_topic: TopicData,
        all_topics: List[TopicData],
        n: int,
    ) -> List[str]:
        """
        Generate n unique plausible wrong answers for a given correct answer.

        Args:
            correct_answer: The keyword that IS the right answer.
            source_topic:   TopicData from which the question was generated.
            all_topics:     All topics in the subject (for cross-topic distractors).
            n:              Number of distractors needed.

        Returns:
            List of n distractor strings, all different from correct_answer.
        """


# ─── Rule-Based Implementation ────────────────────────────────────────────────
class RuleBasedDistractorStrategy(DistractorStrategy):
    """
    Default rule-based distractor generator using layered corpus mining.
    """

    def generate(
        self,
        correct_answer: str,
        source_topic: TopicData,
        all_topics: List[TopicData],
        n: int,
    ) -> List[str]:
        distractors: List[str] = []
        correct_lower = correct_answer.lower()
        seen = {correct_lower}

        def add_if_new(word: str) -> bool:
            """Add word to distractors if it hasn't been used yet."""
            clean = word.strip().lower()
            if clean and clean != correct_lower and clean not in seen and len(clean) > 2:
                seen.add(clean)
                distractors.append(self._capitalise(clean))
                return True
            return False

        # ── Layer 1: Same-topic keywords (excluding correct) ──────────────────
        for kw in source_topic.keywords:
            if len(distractors) >= n:
                break
            add_if_new(kw)

        # ── Layer 2: Cross-topic keywords ─────────────────────────────────────
        other_topics = [t for t in all_topics if t.topic_name != source_topic.topic_name]
        random.shuffle(other_topics)
        for topic in other_topics:
            if len(distractors) >= n:
                break
            for kw in topic.keywords[:5]:  # top-5 from each cross-topic
                if len(distractors) >= n:
                    break
                add_if_new(kw)

        # ── Layer 3: Semantic-visual neighbours (Levenshtein-like confusion) ──
        if len(distractors) < n:
            neighbours = self._find_visual_neighbours(
                correct_answer, source_topic.keywords + [
                    kw for t in all_topics for kw in t.keywords[:10]
                ]
            )
            for nb in neighbours:
                if len(distractors) >= n:
                    break
                add_if_new(nb)

        # ── Layer 4: Generic academic fallback ────────────────────────────────
        if len(distractors) < n:
            pool = [w for w in GENERIC_FALLBACK_POOL if w.lower() != correct_lower]
            random.shuffle(pool)
            for word in pool:
                if len(distractors) >= n:
                    break
                add_if_new(word)

        return distractors[:n]

    @staticmethod
    def _capitalise(word: str) -> str:
        """Title-case multi-word distractors, sentence-case single words."""
        return word.title() if ' ' in word else word.capitalize()

    @staticmethod
    def _find_visual_neighbours(target: str, candidates: List[str], max_dist: int = 3) -> List[str]:
        """
        Find words that are visually similar (small edit distance) to the target.
        Useful for generating plausible confusion errors.
        """
        def levenshtein(s1: str, s2: str) -> int:
            """Standard dynamic-programming Levenshtein distance."""
            if len(s1) < len(s2):
                return levenshtein(s2, s1)
            if len(s2) == 0:
                return len(s1)
            prev_row = list(range(len(s2) + 1))
            for i, c1 in enumerate(s1):
                curr_row = [i + 1]
                for j, c2 in enumerate(s2):
                    insertions = prev_row[j + 1] + 1
                    deletions  = curr_row[j] + 1
                    subs       = prev_row[j] + (c1 != c2)
                    curr_row.append(min(insertions, deletions, subs))
                prev_row = curr_row
            return prev_row[-1]

        t_lower = target.lower()
        neighbours = []
        seen = set()
        for word in candidates:
            w = word.lower()
            if w == t_lower or w in seen:
                continue
            # Only consider words of similar length (±3 chars)
            if abs(len(w) - len(t_lower)) <= 3:
                dist = levenshtein(t_lower, w)
                if 1 <= dist <= max_dist:
                    seen.add(w)
                    neighbours.append(word)
        return neighbours


class DistractorGenerator:
    """
    Facade that the Engine calls to get MCQ distractors.
    Delegates to the injected DistractorStrategy.
    """

    def __init__(self, strategy: Optional[DistractorStrategy] = None):
        """
        Args:
            strategy: Inject a custom DistractorStrategy here for Phase 2.
                      Defaults to RuleBasedDistractorStrategy.
        """
        self._strategy = strategy or RuleBasedDistractorStrategy()

    def get_distractors(
        self,
        correct_answer: str,
        source_topic: TopicData,
        all_topics: List[TopicData],
        n: int = 3,
    ) -> List[str]:
        """
        Public method to generate distractors.

        Args:
            correct_answer: The correct keyword / concept string.
            source_topic:   TopicData the question was generated from.
            all_topics:     Full list of topics for cross-topic mining.
            n:              Number of wrong options needed (default 3 for 4-option MCQ).

        Returns:
            List of n distractor strings.
        """
        return self._strategy.generate(
            correct_answer, source_topic, all_topics, n
        )
