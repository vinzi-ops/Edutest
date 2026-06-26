"""
frames.py
─────────
A library of structural question templates ("frames") for both MCQ and
descriptive question modes.

Design goals:
  - Templates are parameterised with {keyword}, {keyword1}, {keyword2}, etc.
  - Each frame carries a 'difficulty' tag: 'easy' | 'medium' | 'hard'
  - Each frame carries a 'bloom_level' tag aligned to Bloom's Taxonomy
    (remember, understand, apply, analyse, evaluate, create)
  - Frames are categorised by keyword_type (noun_concept, process, comparison,
    cause_effect, definition) so the engine can pick appropriate frames
    for each extracted keyword.

Phase 2 hook: Descriptive frames are used as-is in Phase 1 (displayed to the
              student). In Phase 2, the same frame metadata is passed to the
              DescriptiveEvaluator to set context for AI-based marking rubrics.
"""

import random
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class QuestionFrame:
    """A single parameterised question template."""
    template: str                        # Uses {keyword}, {keyword1}, {keyword2}
    difficulty: str                      # 'easy' | 'medium' | 'hard'
    bloom_level: str                     # Bloom's Taxonomy level
    keyword_type: str                    # What kind of keyword slot(s) it expects
    requires_two_keywords: bool = False  # True if template needs {keyword1} & {keyword2}
    mode: str = 'both'                  # 'mcq' | 'descriptive' | 'both'

    def render(self, keyword1: str, keyword2: Optional[str] = None) -> str:
        """Fill template slots with actual keyword values."""
        text = self.template.replace('{keyword}', keyword1)
        if keyword2 and self.requires_two_keywords:
            text = text.replace('{keyword1}', keyword1).replace('{keyword2}', keyword2)
        return text


# ─── MCQ-Optimised Frames ─────────────────────────────────────────────────────
MCQ_FRAMES: List[QuestionFrame] = [
    # ── Remember / Define ────────────────────────────────────────────────────
    QuestionFrame(
        template="What is the definition of {keyword}?",
        difficulty='easy', bloom_level='remember',
        keyword_type='noun_concept', mode='mcq'
    ),
    QuestionFrame(
        template="Which of the following best describes {keyword}?",
        difficulty='easy', bloom_level='remember',
        keyword_type='noun_concept', mode='mcq'
    ),
    QuestionFrame(
        template="The term '{keyword}' refers to which of the following?",
        difficulty='easy', bloom_level='remember',
        keyword_type='noun_concept', mode='mcq'
    ),
    QuestionFrame(
        template="Who first proposed the concept of {keyword}?",
        difficulty='easy', bloom_level='remember',
        keyword_type='noun_concept', mode='mcq'
    ),
    # ── Understand / Explain ─────────────────────────────────────────────────
    QuestionFrame(
        template="What is the primary function of {keyword}?",
        difficulty='medium', bloom_level='understand',
        keyword_type='noun_concept', mode='mcq'
    ),
    QuestionFrame(
        template="Which statement correctly explains {keyword}?",
        difficulty='medium', bloom_level='understand',
        keyword_type='process', mode='mcq'
    ),
    QuestionFrame(
        template="During the process of {keyword}, what happens?",
        difficulty='medium', bloom_level='understand',
        keyword_type='process', mode='mcq'
    ),
    QuestionFrame(
        template="What is an example of {keyword} in real life?",
        difficulty='medium', bloom_level='understand',
        keyword_type='noun_concept', mode='mcq'
    ),
    # ── Apply ────────────────────────────────────────────────────────────────
    QuestionFrame(
        template="In which situation would {keyword} be most applicable?",
        difficulty='medium', bloom_level='apply',
        keyword_type='process', mode='mcq'
    ),
    QuestionFrame(
        template="What is the result when {keyword} occurs in a system?",
        difficulty='medium', bloom_level='apply',
        keyword_type='process', mode='mcq'
    ),
    # ── Analyse / Two-keyword ─────────────────────────────────────────────────
    QuestionFrame(
        template="What is the key difference between {keyword1} and {keyword2}?",
        difficulty='hard', bloom_level='analyse',
        keyword_type='comparison', requires_two_keywords=True, mode='mcq'
    ),
    QuestionFrame(
        template="How does {keyword1} relate to {keyword2}?",
        difficulty='hard', bloom_level='analyse',
        keyword_type='comparison', requires_two_keywords=True, mode='mcq'
    ),
    QuestionFrame(
        template="Which of the following is a consequence of {keyword1} on {keyword2}?",
        difficulty='hard', bloom_level='analyse',
        keyword_type='cause_effect', requires_two_keywords=True, mode='mcq'
    ),
    QuestionFrame(
        template="What would happen to {keyword1} if {keyword2} were absent?",
        difficulty='hard', bloom_level='evaluate',
        keyword_type='cause_effect', requires_two_keywords=True, mode='mcq'
    ),
]


# ─── Descriptive Frames ───────────────────────────────────────────────────────
DESCRIPTIVE_FRAMES: List[QuestionFrame] = [
    # ── Short Answer (2–3 marks) ──────────────────────────────────────────────
    QuestionFrame(
        template="Define {keyword} and state its significance.",
        difficulty='easy', bloom_level='remember',
        keyword_type='noun_concept', mode='descriptive'
    ),
    QuestionFrame(
        template="Explain the process of {keyword} with a suitable example.",
        difficulty='medium', bloom_level='understand',
        keyword_type='process', mode='descriptive'
    ),
    QuestionFrame(
        template="State the laws or principles governing {keyword}.",
        difficulty='medium', bloom_level='remember',
        keyword_type='noun_concept', mode='descriptive'
    ),
    # ── Long Answer / Essay (5 marks) ─────────────────────────────────────────
    QuestionFrame(
        template="Describe the role of {keyword} in detail, with examples and applications.",
        difficulty='medium', bloom_level='understand',
        keyword_type='noun_concept', mode='descriptive'
    ),
    QuestionFrame(
        template="Analyse the relationship between {keyword1} and {keyword2}, "
                 "highlighting their interdependence.",
        difficulty='hard', bloom_level='analyse',
        keyword_type='comparison', requires_two_keywords=True, mode='descriptive'
    ),
    QuestionFrame(
        template="Critically evaluate the importance of {keyword} in the context of "
                 "modern science/mathematics.",
        difficulty='hard', bloom_level='evaluate',
        keyword_type='noun_concept', mode='descriptive'
    ),
    QuestionFrame(
        template="Compare and contrast {keyword1} and {keyword2}, "
                 "giving at least two points of similarity and difference.",
        difficulty='hard', bloom_level='analyse',
        keyword_type='comparison', requires_two_keywords=True, mode='descriptive'
    ),
    QuestionFrame(
        template="With a labelled diagram (where applicable), explain {keyword}.",
        difficulty='medium', bloom_level='understand',
        keyword_type='noun_concept', mode='descriptive'
    ),
    QuestionFrame(
        template="What would be the consequence if {keyword} did not exist? "
                 "Justify your answer.",
        difficulty='hard', bloom_level='evaluate',
        keyword_type='noun_concept', mode='descriptive'
    ),
    QuestionFrame(
        template="Explain the cause-and-effect relationship between {keyword1} and "
                 "{keyword2} with relevant examples.",
        difficulty='hard', bloom_level='analyse',
        keyword_type='cause_effect', requires_two_keywords=True, mode='descriptive'
    ),
]

ALL_FRAMES: List[QuestionFrame] = MCQ_FRAMES + DESCRIPTIVE_FRAMES


class FrameSelector:
    """
    Selects appropriate question frames given a mode, difficulty distribution,
    and keyword type.
    """

    # Desired difficulty distribution: easy:medium:hard = 20:50:30
    DIFFICULTY_WEIGHTS = {'easy': 0.20, 'medium': 0.50, 'hard': 0.30}

    def __init__(self, mode: str = 'mcq'):
        """
        Args:
            mode: 'mcq' or 'descriptive'
        """
        self.mode = mode
        self._pool = [
            f for f in ALL_FRAMES
            if f.mode in (mode, 'both')
        ]

    def pick(
        self,
        keyword_type: str = 'noun_concept',
        requires_two: bool = False,
        difficulty: Optional[str] = None,
        used_frames: Optional[set] = None,
    ) -> Optional[QuestionFrame]:
        """
        Pick the best matching frame from the pool.

        Args:
            keyword_type:   Type of keyword ('noun_concept', 'process', etc.)
            requires_two:   Whether a second keyword is available.
            difficulty:     Force a specific difficulty; None = weighted random.
            used_frames:    Set of already-used template strings (avoid repeats).

        Returns:
            A QuestionFrame, or None if no suitable frame exists.
        """
        used_frames = used_frames or set()

        candidates = [
            f for f in self._pool
            if f.requires_two_keywords == requires_two
            and f.template not in used_frames
        ]

        # Try matching keyword_type; fall back to any candidate
        typed = [c for c in candidates if c.keyword_type == keyword_type]
        pool = typed if typed else candidates

        if not pool:
            return None

        # Choose difficulty via weighted random if not specified
        if difficulty is None:
            r = random.random()
            cumulative = 0.0
            chosen_difficulty = 'medium'
            for diff, weight in self.DIFFICULTY_WEIGHTS.items():
                cumulative += weight
                if r < cumulative:
                    chosen_difficulty = diff
                    break
            difficulty = chosen_difficulty

        # Filter by difficulty; fall back to any
        diff_pool = [c for c in pool if c.difficulty == difficulty]
        final_pool = diff_pool if diff_pool else pool

        return random.choice(final_pool)
