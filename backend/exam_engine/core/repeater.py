"""
repeater.py
───────────
Session-level duplicate prevention for both questions and keywords.

The RepeaterControl is intentionally a lightweight, in-memory object that lives
for the duration of a single test generation pipeline call. It is stateless
between API requests — persistence (e.g. across multiple test attempts by the
same student) can be added in Phase 2 by connecting this to a Django model.

Phase 2 hook:
    class PersistentRepeaterControl(RepeaterControl):
        def __init__(self, student_id):
            super().__init__()
            self._load_from_db(student_id)   # load past session history
        def save(self, student_id):
            self._save_to_db(student_id)     # persist after test generation
"""

import hashlib
import logging
from typing import Set, List, Optional

logger = logging.getLogger(__name__)


class RepeaterControl:
    """
    Tracks used keywords and question text hashes within a single test instance
    to guarantee no repeated questions or reused answer keywords.
    """

    def __init__(self):
        self._used_keywords: Set[str] = set()
        self._used_question_hashes: Set[str] = set()
        self._generation_count: int = 0   # total questions generated so far

    # ── Public API ────────────────────────────────────────────────────────────

    def is_keyword_used(self, keyword: str) -> bool:
        """Check whether a keyword has already been used as a correct answer."""
        return keyword.lower().strip() in self._used_keywords

    def mark_keyword_used(self, keyword: str) -> None:
        """Register a keyword as used (it was assigned as a correct answer)."""
        self._used_keywords.add(keyword.lower().strip())

    def is_question_duplicate(self, question_text: str) -> bool:
        """
        Check whether a question is a near-duplicate of one already generated.
        Uses a stable hash of the normalised question text.
        """
        h = self._hash(question_text)
        return h in self._used_question_hashes

    def mark_question_used(self, question_text: str) -> None:
        """Register a question text as generated."""
        self._used_question_hashes.add(self._hash(question_text))
        self._generation_count += 1

    def pick_unused_keyword(self, keywords: List[str]) -> Optional[str]:
        """
        Return the first keyword from the list that hasn't been used yet.
        Returns None if all keywords are exhausted.
        """
        for kw in keywords:
            if not self.is_keyword_used(kw):
                return kw
        return None

    def pick_two_unused_keywords(
        self, keywords: List[str]
    ) -> Optional[tuple]:
        """
        Return a pair of distinct unused keywords from the list.
        Returns (kw1, kw2) or None if fewer than 2 unused keywords remain.
        """
        unused = [kw for kw in keywords if not self.is_keyword_used(kw)]
        if len(unused) < 2:
            return None
        return (unused[0], unused[1])

    @property
    def total_generated(self) -> int:
        return self._generation_count

    def reset(self) -> None:
        """Reset state for a fresh test generation (same instance reuse)."""
        self._used_keywords.clear()
        self._used_question_hashes.clear()
        self._generation_count = 0
        logger.debug("RepeaterControl state reset.")

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _hash(text: str) -> str:
        """
        Create a stable 8-character hash of normalised text.
        Normalisation: lowercase, strip punctuation, collapse whitespace.
        """
        import re
        normalised = re.sub(r'\s+', ' ', text.lower().strip())
        normalised = re.sub(r'[^\w\s]', '', normalised)
        return hashlib.md5(normalised.encode('utf-8')).hexdigest()[:8]
