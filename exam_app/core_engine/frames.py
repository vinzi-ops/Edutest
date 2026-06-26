"""
exam_app/core_engine/frames.py

Question Frame Module.
Provides structural templates for both MCQ and Descriptive question types.
Templates are parameterised with {keyword} placeholders filled at runtime.

Design philosophy:
  - Bloom's Taxonomy levels are embedded: Recall → Understand → Apply → Analyse
  - Each frame maps to a difficulty: 'easy' | 'medium' | 'hard'
  - Descriptive frames are open-ended, analytical prompts
  - All templates are pure Python strings — no AI needed to select them
"""

import random
from typing import List, Dict, Optional, Tuple

# ---------------------------------------------------------------------------
# Type alias
# ---------------------------------------------------------------------------
Frame = Dict  # {'template': str, 'difficulty': str, 'bloom_level': str}


# ---------------------------------------------------------------------------
# MCQ Frame Templates
# ---------------------------------------------------------------------------
MCQ_FRAMES: List[Frame] = [

    # --- Recall / Knowledge (Bloom L1) ---
    {
        'template':    "What is the definition of {keyword}?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },
    {
        'template':    "Which of the following best describes {keyword}?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },
    {
        'template':    "{keyword} is primarily concerned with which of the following?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },
    {
        'template':    "What is the SI unit associated with {keyword}?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },
    {
        'template':    "Who is credited with the discovery of {keyword}?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },
    {
        'template':    "Which statement about {keyword} is correct?",
        'difficulty':  'easy',
        'bloom_level': 'recall',
    },

    # --- Understanding / Comprehension (Bloom L2) ---
    {
        'template':    "What is the primary function of {keyword} in its context?",
        'difficulty':  'medium',
        'bloom_level': 'understand',
    },
    {
        'template':    "How does {keyword} differ from {keyword2}?",
        'difficulty':  'medium',
        'bloom_level': 'understand',
        'requires_two': True,
    },
    {
        'template':    "Which of the following is a characteristic property of {keyword}?",
        'difficulty':  'medium',
        'bloom_level': 'understand',
    },
    {
        'template':    "What happens when {keyword} is subjected to {keyword2}?",
        'difficulty':  'medium',
        'bloom_level': 'understand',
        'requires_two': True,
    },
    {
        'template':    "The significance of {keyword} in the given topic is best explained by:",
        'difficulty':  'medium',
        'bloom_level': 'understand',
    },
    {
        'template':    "Which of the following is NOT true about {keyword}?",
        'difficulty':  'medium',
        'bloom_level': 'understand',
    },

    # --- Application (Bloom L3) ---
    {
        'template':    "In which scenario would {keyword} be most applicable?",
        'difficulty':  'medium',
        'bloom_level': 'apply',
    },
    {
        'template':    "If {keyword} is doubled, which of the following outcomes is expected?",
        'difficulty':  'hard',
        'bloom_level': 'apply',
    },
    {
        'template':    "A student observes {keyword} in an experiment. What conclusion can be drawn?",
        'difficulty':  'hard',
        'bloom_level': 'apply',
    },

    # --- Analysis (Bloom L4) ---
    {
        'template':    "Analyse the relationship between {keyword} and {keyword2}.",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
        'requires_two': True,
    },
    {
        'template':    "Which factor most significantly influences {keyword}?",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
    },
    {
        'template':    "What would be the consequence of the absence of {keyword} in a system?",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
    },
    {
        'template':    "Compare and contrast the roles of {keyword} and {keyword2} in the given topic.",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
        'requires_two': True,
    },
]


# ---------------------------------------------------------------------------
# Descriptive Frame Templates
# ---------------------------------------------------------------------------
DESCRIPTIVE_FRAMES: List[Frame] = [

    # --- Short Answer (2–3 marks) ---
    {
        'template':    "Define {keyword} and state two of its key properties.",
        'difficulty':  'easy',
        'bloom_level': 'recall',
        'marks':       3,
    },
    {
        'template':    "Briefly explain the significance of {keyword} with a suitable example.",
        'difficulty':  'easy',
        'bloom_level': 'understand',
        'marks':       3,
    },
    {
        'template':    "State and explain the principle underlying {keyword}.",
        'difficulty':  'medium',
        'bloom_level': 'understand',
        'marks':       3,
    },

    # --- Long Answer (5 marks) ---
    {
        'template':    "Explain the process of {keyword} in detail. Include a labelled diagram where appropriate.",
        'difficulty':  'medium',
        'bloom_level': 'understand',
        'marks':       5,
    },
    {
        'template':    "Discuss the relationship between {keyword} and {keyword2}, citing examples from real life.",
        'difficulty':  'medium',
        'bloom_level': 'apply',
        'marks':       5,
        'requires_two': True,
    },
    {
        'template':    "How does {keyword} influence the broader topic it belongs to? Justify your answer with evidence.",
        'difficulty':  'hard',
        'bloom_level': 'apply',
        'marks':       5,
    },

    # --- Essay / Extended Answer (8–10 marks) ---
    {
        'template':    "Critically analyse the role of {keyword} in {keyword2}. Support your analysis with data, examples, and logical reasoning.",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
        'marks':       8,
        'requires_two': True,
    },
    {
        'template':    "Write a detailed essay on {keyword}, covering its definition, types, importance, and limitations.",
        'difficulty':  'hard',
        'bloom_level': 'analyse',
        'marks':       10,
    },
    {
        'template':    "Evaluate the impact of {keyword} on {keyword2}. What improvements or alternatives would you suggest?",
        'difficulty':  'hard',
        'bloom_level': 'evaluate',
        'marks':       8,
        'requires_two': True,
    },
]


# ---------------------------------------------------------------------------
# Difficulty weight map (for proportional selection)
# ---------------------------------------------------------------------------
DIFFICULTY_WEIGHTS = {
    'easy':   0.40,
    'medium': 0.40,
    'hard':   0.20,
}


class FrameSelector:
    """
    Selects and fills question frame templates.
    Applies difficulty-weighted sampling to produce varied question sets.
    """

    def __init__(self, mode: str = 'mcq'):
        """
        Args:
            mode: 'mcq' or 'descriptive'
        """
        self.mode   = mode
        self._pool  = MCQ_FRAMES if mode == 'mcq' else DESCRIPTIVE_FRAMES

    def _frames_by_difficulty(self, difficulty: str) -> List[Frame]:
        return [f for f in self._pool if f['difficulty'] == difficulty]

    def sample_frame(self, difficulty: Optional[str] = None) -> Frame:
        """
        Return a randomly chosen frame, optionally filtered by difficulty.
        If difficulty is None, sample across all levels by weight.
        """
        if difficulty:
            candidates = self._frames_by_difficulty(difficulty)
            if not candidates:
                candidates = self._pool
        else:
            difficulties = list(DIFFICULTY_WEIGHTS.keys())
            weights      = list(DIFFICULTY_WEIGHTS.values())
            chosen_diff  = random.choices(difficulties, weights=weights, k=1)[0]
            candidates   = self._frames_by_difficulty(chosen_diff) or self._pool

        return random.choice(candidates)

    def fill_frame(self, frame: Frame,
                   keyword: str,
                   keyword2: Optional[str] = None) -> str:
        """
        Substitute placeholders in the frame template with actual keywords.
        Capitalises and cleans keywords for natural language output.
        """
        k1 = keyword.replace('_', ' ').title()
        k2 = (keyword2 or 'the given concept').replace('_', ' ').title()

        question = frame['template']
        question = question.replace('{keyword}', k1)
        question = question.replace('{keyword2}', k2)
        return question

    def build_question(self, keyword: str,
                       keyword2: Optional[str] = None,
                       difficulty: Optional[str] = None) -> Tuple[str, Frame]:
        """
        End-to-end: pick a frame and fill it with keywords.
        Returns (question_text, frame_metadata).
        """
        needs_two = keyword2 is not None
        # Filter to frames matching the two-keyword requirement
        candidates = [
            f for f in self._pool
            if f.get('requires_two', False) == needs_two
            and (difficulty is None or f['difficulty'] == difficulty)
        ]
        if not candidates:
            candidates = self._pool

        frame    = random.choice(candidates)
        question = self.fill_frame(frame, keyword, keyword2)
        return question, frame
