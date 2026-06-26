"""
exam_app/core_engine/engine.py

Engine Controller & JSON Serializer.
The single entry-point for the Core Question Generation pipeline.

Accepts: standard, subject, mode, num_questions
Returns: structured JSON payload ready for the frontend.

Pipeline:
  1. WeightageManager  → topic allocation
  2. KnowledgeBank     → keywords per topic
  3. RepeaterControl   → filter already-used keywords
  4. FrameSelector     → pick + fill question template
  5. DistractorGenerator → MCQ wrong options
  6. Serialise         → return clean dict / JSON

Phase 2 hook:
  Descriptive answers are routed through BaseDescriptiveEvaluator.
  Switch the evaluator by changing EVALUATOR_CLASS below.
"""

import uuid
import random
import logging
from typing import Dict, List, Optional, Any

from .knowledge_bank        import KnowledgeBank
from .weightage             import WeightageManager
from .frames                import FrameSelector
from .distractors           import DistractorGenerator
from .repeater              import RepeaterControl
from .descriptive_evaluator import (
    BaseDescriptiveEvaluator,
    PendingReviewEvaluator,
    KeywordOverlapEvaluator,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Phase 2 — swap this to KeywordOverlapEvaluator or AIAPIEvaluator
# ---------------------------------------------------------------------------
EVALUATOR_CLASS: type = PendingReviewEvaluator

# ---------------------------------------------------------------------------
# Subject metadata (displayed on the frontend)
# ---------------------------------------------------------------------------
SUBJECT_CATALOGUE: Dict[str, Dict[str, List[Dict]]] = {
    "10": {
        "subjects": [
            {"id": "mathematics",    "label": "Mathematics",    "icon": "📐"},
            {"id": "science",        "label": "Science",        "icon": "🔬"},
            {"id": "social_science", "label": "Social Science", "icon": "🌍"},
            {"id": "english",        "label": "English",        "icon": "📖"},
        ]
    },
    "11": {
        "subjects": [
            {"id": "mathematics", "label": "Mathematics", "icon": "📐"},
            {"id": "physics",     "label": "Physics",     "icon": "⚛️"},
            {"id": "chemistry",   "label": "Chemistry",   "icon": "🧪"},
            {"id": "biology",     "label": "Biology",     "icon": "🧬"},
        ]
    },
    "12": {
        "subjects": [
            {"id": "mathematics", "label": "Mathematics", "icon": "📐"},
            {"id": "physics",     "label": "Physics",     "icon": "⚛️"},
            {"id": "chemistry",   "label": "Chemistry",   "icon": "🧪"},
            {"id": "biology",     "label": "Biology",     "icon": "🧬"},
        ]
    },
}


class QuestionEngine:
    """
    Orchestrates the question generation pipeline for one test session.

    Usage:
        engine  = QuestionEngine(standard='11', subject='physics',
                                  mode='mcq', num_questions=10)
        payload = engine.generate()
        # payload is a dict ready for json.dumps()
    """

    DEFAULT_Q_COUNT = 10
    MAX_Q_COUNT     = 30

    def __init__(self,
                 standard:      str,
                 subject:       str,
                 mode:          str,
                 num_questions: int = DEFAULT_Q_COUNT,
                 session_data:  Optional[Dict] = None):

        self.standard      = standard
        self.subject       = subject.lower().replace(' ', '_')
        self.mode          = mode.lower()            # 'mcq' | 'descriptive'
        self.num_questions = min(num_questions, self.MAX_Q_COUNT)
        self.session_id    = str(uuid.uuid4())

        # Core modules
        self._kb        = KnowledgeBank(standard, self.subject)
        self._wm        = WeightageManager(standard, self.subject)
        self._repeater  = RepeaterControl(session_data)
        self._frames    = FrameSelector(mode=self.mode)
        self._evaluator: BaseDescriptiveEvaluator = EVALUATOR_CLASS()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self) -> Dict[str, Any]:
        """
        Run the full pipeline and return a JSON-serialisable dict.

        Return structure:
        {
            "session_id":    "...",
            "standard":      "11",
            "subject":       "physics",
            "mode":          "mcq",
            "timer_minutes": 30,
            "questions": [
                {
                    "id":       1,
                    "text":     "What is the primary function of ...?",
                    "topic":    "waves",
                    "difficulty": "medium",
                    "bloom_level": "understand",
                    # MCQ only:
                    "options":  ["Option A", "Option B", "Option C", "Option D"],
                    "answer_index": 2,       # index of correct option
                    # Descriptive only:
                    "marks":    5,
                }
            ]
        }
        """
        if not self._kb.is_loaded():
            # Corpus file missing → generate questions from weightage topics alone
            logger.warning(
                "Knowledge base not found for %s/%s. Using fallback generation.",
                self.standard, self.subject
            )
            return self._fallback_payload()

        questions = []
        allocation = self._wm.proportional_allocation(self.num_questions)

        for topic, count in allocation:
            topic_questions = self._generate_topic_questions(topic, count)
            questions.extend(topic_questions)

        # If allocation produced fewer than requested (edge case), top up
        if len(questions) < self.num_questions:
            extra_needed = self.num_questions - len(questions)
            questions   += self._generate_extra(extra_needed)

        # Shuffle for a natural exam feel
        random.shuffle(questions)

        # Re-number sequentially after shuffle
        for idx, q in enumerate(questions, start=1):
            q['id'] = idx

        return self._build_payload(questions)

    # ------------------------------------------------------------------
    # Internal pipeline steps
    # ------------------------------------------------------------------

    def _generate_topic_questions(self, topic: str, count: int) -> List[Dict]:
        """Generate `count` questions from the given topic."""
        keywords  = self._kb.get_keywords_for_topic(topic, n=count * 3)
        available = self._repeater.filter_unused_keywords(keywords)

        if not available:
            # All keywords exhausted — try broadening to full corpus
            all_kw    = [kw for kws in self._kb.get_all_keywords().values()
                         for kw in kws]
            available = self._repeater.filter_unused_keywords(all_kw)

        if not available:
            return []  # Corpus fully exhausted

        questions = []
        for _ in range(count):
            if not available:
                break

            keyword = random.choice(available)
            available.remove(keyword)

            # Optionally pick a second keyword for two-keyword frames
            keyword2 = None
            if len(available) > 1 and random.random() > 0.5:
                keyword2 = random.choice(
                    [kw for kw in available if kw != keyword]
                )

            question_text, frame = self._frames.build_question(keyword, keyword2)

            # Deduplication check
            if self._repeater.is_question_used(question_text):
                continue

            q_dict = {
                'id':          0,  # renumbered later
                'text':        question_text,
                'topic':       topic.replace('_', ' ').title(),
                'difficulty':  frame.get('difficulty', 'medium'),
                'bloom_level': frame.get('bloom_level', 'recall'),
            }

            if self.mode == 'mcq':
                distractor_gen = DistractorGenerator(
                    topic_keywords=self._kb.get_keywords_for_topic(topic, n=20)
                )
                options, correct_idx = distractor_gen.build_options(keyword)
                q_dict['options']      = options
                q_dict['answer_index'] = correct_idx

            else:  # descriptive
                q_dict['marks'] = frame.get('marks', 5)
                # PHASE B HOOK — store the exact keyword(s) that generated
                # this question, plus a handful of related topic keywords.
                # The PDF evaluation engine reads these to know what
                # concepts the student's answer is expected to contain.
                related = [
                    kw for kw in self._kb.get_keywords_for_topic(topic, n=8)
                    if kw != keyword
                ][:5]
                q_dict['source_keyword']   = keyword
                q_dict['related_keywords'] = ([keyword2] if keyword2 else []) + related

            self._repeater.mark_keyword_used(keyword)
            self._repeater.mark_question_used(question_text)
            questions.append(q_dict)

        return questions

    def _generate_extra(self, count: int) -> List[Dict]:
        """Top-up generator when allocation falls short."""
        all_keywords = [
            kw for kws in self._kb.get_all_keywords().values() for kw in kws
        ]
        available = self._repeater.filter_unused_keywords(all_keywords)
        random.shuffle(available)
        extra = []
        for keyword in available[:count]:
            question_text, frame = self._frames.build_question(keyword)
            q_dict = {
                'id':          0,
                'text':        question_text,
                'topic':       'General',
                'difficulty':  frame.get('difficulty', 'medium'),
                'bloom_level': frame.get('bloom_level', 'recall'),
            }
            if self.mode == 'mcq':
                distractor_gen = DistractorGenerator(topic_keywords=available)
                options, correct_idx = distractor_gen.build_options(keyword)
                q_dict['options']      = options
                q_dict['answer_index'] = correct_idx
            else:
                q_dict['marks'] = frame.get('marks', 5)
                q_dict['source_keyword']   = keyword
                q_dict['related_keywords'] = available[:5]
            self._repeater.mark_keyword_used(keyword)
            extra.append(q_dict)
        return extra

    def _build_payload(self, questions: List[Dict]) -> Dict[str, Any]:
        """Wrap generated questions in the full API payload."""
        total_marks = (
            sum(q.get('marks', 0) for q in questions)
            if self.mode == 'descriptive'
            else len(questions)
        )
        # MCQ needs less time per question (recall/recognition).
        # Descriptive needs more time per question (writing answers).
        if self.mode == 'mcq':
            timer_minutes = max(len(questions) * 2, 10)   # 2 min/Q, min 10 min
        else:
            timer_minutes = max(len(questions) * 5, 15)   # 5 min/Q, min 15 min

        return {
            'session_id':    self.session_id,
            'standard':      self.standard,
            'subject':       self.subject.replace('_', ' ').title(),
            'mode':          self.mode,
            'total_marks':   total_marks,
            'timer_minutes': timer_minutes,
            'questions':     questions,
        }

    def _fallback_payload(self) -> Dict[str, Any]:
        """
        When no corpus file exists, return a minimal payload with
        template placeholder questions — production would never hit this
        with a complete knowledge_base directory.
        """
        topics   = self._wm.get_topics() or ['general']
        questions = []
        for i in range(self.num_questions):
            topic    = topics[i % len(topics)]
            keyword  = topic.replace('_', ' ')
            q_text, frame = self._frames.build_question(keyword)
            q_dict = {
                'id':          i + 1,
                'text':        q_text,
                'topic':       topic.replace('_', ' ').title(),
                'difficulty':  frame.get('difficulty', 'medium'),
                'bloom_level': frame.get('bloom_level', 'recall'),
            }
            if self.mode == 'mcq':
                distractor_gen = DistractorGenerator()
                options, correct_idx = distractor_gen.build_options(keyword)
                q_dict['options']      = options
                q_dict['answer_index'] = correct_idx
            else:
                q_dict['marks'] = frame.get('marks', 5)
                q_dict['source_keyword']   = keyword
                q_dict['related_keywords'] = []
            questions.append(q_dict)

        return self._build_payload(questions)

    # ------------------------------------------------------------------
    # Session state export (for RepeaterControl persistence)
    # ------------------------------------------------------------------

    def get_session_state(self) -> Dict:
        """Return repeater state for storage in Django session."""
        return self._repeater.to_session_dict()


# ---------------------------------------------------------------------------
# Convenience function (called from Django views)
# ---------------------------------------------------------------------------

def get_subjects_for_standard(standard: str) -> List[Dict]:
    """Return the subject catalogue for a given standard."""
    data = SUBJECT_CATALOGUE.get(str(standard), {})
    return data.get('subjects', [])


def run_engine(standard: str, subject: str, mode: str,
               num_questions: int = 10,
               session_data: Optional[Dict] = None) -> Dict:
    """
    Top-level convenience wrapper for Django views.
    Returns the JSON-ready payload dict.
    """
    engine = QuestionEngine(
        standard      = standard,
        subject       = subject,
        mode          = mode,
        num_questions = num_questions,
        session_data  = session_data,
    )
    return engine.generate()
