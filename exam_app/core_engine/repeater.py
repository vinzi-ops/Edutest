"""
exam_app/core_engine/repeater.py

Repeater Control Module.
Tracks a student's session history to guarantee no keyword, question frame,
or topic is repeated within the same test instance.

This is a pure in-memory module; the Django view layer is responsible for
persisting or clearing session state between API calls.

Design:
  - Thread-local in a single-session context (safe for Django dev server).
  - For production multi-worker deployments, back this with Redis or DB sessions.
"""

from typing import Set, Dict, List, Optional


class RepeaterControl:
    """
    Stateful guard that prevents duplicate questions within one test.

    Tracks:
      - used_keywords: set of keyword strings already used as correct answers
      - used_topics:   set of topic names that have reached their max allocation
      - used_frames:   set of (frame_template_snippet, keyword) pairs to prevent
                       reusing the exact same question text
    """

    def __init__(self, session_data: Optional[Dict] = None):
        """
        Args:
            session_data: optionally restored from Django request.session so
                          state persists across API round-trips in the same exam.
        """
        if session_data:
            self._used_keywords: Set[str] = set(session_data.get('keywords', []))
            self._used_topics:   Set[str] = set(session_data.get('topics', []))
            self._used_frames:   Set[str] = set(session_data.get('frames', []))
            self._question_count: int     = session_data.get('count', 0)
        else:
            self._used_keywords = set()
            self._used_topics   = set()
            self._used_frames   = set()
            self._question_count = 0

    # ------------------------------------------------------------------
    # Keyword management
    # ------------------------------------------------------------------

    def mark_keyword_used(self, keyword: str):
        """Record a keyword as consumed."""
        self._used_keywords.add(keyword.lower())

    def is_keyword_used(self, keyword: str) -> bool:
        """Return True if this keyword has already been used."""
        return keyword.lower() in self._used_keywords

    def filter_unused_keywords(self, keywords: List[str]) -> List[str]:
        """Return only keywords not yet used in this session."""
        return [kw for kw in keywords if not self.is_keyword_used(kw)]

    # ------------------------------------------------------------------
    # Topic management
    # ------------------------------------------------------------------

    def mark_topic_exhausted(self, topic: str):
        """Mark a topic as fully consumed (all its keywords used)."""
        self._used_topics.add(topic.lower())

    def is_topic_exhausted(self, topic: str) -> bool:
        return topic.lower() in self._used_topics

    # ------------------------------------------------------------------
    # Frame deduplication (exact question text)
    # ------------------------------------------------------------------

    def mark_question_used(self, question_text: str):
        """
        Record the question text (normalised) to prevent verbatim repeats.
        Uses a fingerprint (first 60 chars lowercase) instead of full text.
        """
        fingerprint = question_text.lower().strip()[:60]
        self._used_frames.add(fingerprint)
        self._question_count += 1

    def is_question_used(self, question_text: str) -> bool:
        fingerprint = question_text.lower().strip()[:60]
        return fingerprint in self._used_frames

    # ------------------------------------------------------------------
    # Session serialisation (for Django request.session storage)
    # ------------------------------------------------------------------

    def to_session_dict(self) -> Dict:
        """Serialise state for storage in Django's session backend."""
        return {
            'keywords': list(self._used_keywords),
            'topics':   list(self._used_topics),
            'frames':   list(self._used_frames),
            'count':    self._question_count,
        }

    def reset(self):
        """Clear all tracking (call at the start of each new test)."""
        self._used_keywords.clear()
        self._used_topics.clear()
        self._used_frames.clear()
        self._question_count = 0

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    @property
    def total_questions_generated(self) -> int:
        return self._question_count

    @property
    def unique_keywords_used(self) -> int:
        return len(self._used_keywords)

    def __repr__(self):
        return (
            f"RepeaterControl("
            f"keywords={len(self._used_keywords)}, "
            f"topics={len(self._used_topics)}, "
            f"questions={self._question_count})"
        )
