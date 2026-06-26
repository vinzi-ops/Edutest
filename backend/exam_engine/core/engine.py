"""
engine.py
─────────
ExamEngine — The central controller that orchestrates the full question
generation pipeline and returns a clean, structured JSON-serialisable payload.

Pipeline flow:
    Request (standard, subject, mode, count)
        │
        ▼
    KnowledgeBank.load()     →  List[TopicData]
        │
        ▼
    WeightageManager.allocate() →  List[WeightedTopic]
        │
        ▼
    For each WeightedTopic:
        │── FrameSelector.pick()       →  QuestionFrame
        │── RepeaterControl checks     →  (no duplicate keywords / questions)
        │── DistractorGenerator        →  List[str]  (MCQ only)
        └── Build Question dict
        │
        ▼
    JSON Payload → Django View → Frontend

Phase 2 hook: ExamEngine accepts an optional `evaluator` argument.
              The evaluator is invoked when a descriptive submission arrives
              at the /api/exam/submit/ endpoint.
"""

import uuid
import random
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

from django.conf import settings

from exam_engine.core.knowledge_bank import KnowledgeBank, TopicData
from exam_engine.core.weightage import WeightageManager, WeightedTopic
from exam_engine.core.frames import FrameSelector
from exam_engine.core.distractors import DistractorGenerator
from exam_engine.core.repeater import RepeaterControl
from exam_engine.core.descriptive_evaluator import (
    DescriptiveEvaluator, StubEvaluator,
    StudentAnswer, EvaluationReport,
)

logger = logging.getLogger(__name__)


# ─── Subject Catalogue ────────────────────────────────────────────────────────
# Drives the frontend subject cards; reflects available KB files.
SUBJECT_CATALOGUE: Dict[str, List[Dict[str, str]]] = {
    '10th': [
        {'id': 'science',        'label': 'Science',        'icon': '🔬'},
        {'id': 'mathematics',    'label': 'Mathematics',    'icon': '📐'},
        {'id': 'social science', 'label': 'Social Science', 'icon': '🌍'},
        {'id': 'english',        'label': 'English',        'icon': '📚'},
    ],
    '11th': [
        {'id': 'physics',        'label': 'Physics',        'icon': '⚛️'},
        {'id': 'chemistry',      'label': 'Chemistry',      'icon': '🧪'},
        {'id': 'mathematics',    'label': 'Mathematics',    'icon': '📐'},
        {'id': 'biology',        'label': 'Biology',        'icon': '🧬'},
    ],
    '12th': [
        {'id': 'physics',        'label': 'Physics',        'icon': '⚛️'},
        {'id': 'chemistry',      'label': 'Chemistry',      'icon': '🧪'},
        {'id': 'mathematics',    'label': 'Mathematics',    'icon': '📐'},
        {'id': 'biology',        'label': 'Biology',        'icon': '🧬'},
    ],
}


class ExamEngine:
    """
    The central orchestrator for question set generation.

    Usage:
        engine = ExamEngine()
        payload = engine.generate(standard='10th', subject='science',
                                   mode='mcq', question_count=10)
    """

    def __init__(
        self,
        evaluator: Optional[DescriptiveEvaluator] = None,
        knowledge_base_dir: Optional[Path] = None,
    ):
        """
        Args:
            evaluator:           Phase 2 evaluator injection point.
                                 Defaults to StubEvaluator (pending review).
            knowledge_base_dir:  Override the KB directory (useful for testing).
        """
        kb_dir = knowledge_base_dir or getattr(
            settings, 'KNOWLEDGE_BASE_DIR',
            Path(__file__).resolve().parent.parent.parent / 'knowledge_base'
        )
        self._kb = KnowledgeBank(base_dir=kb_dir)
        self._weightage = WeightageManager()
        self._distractor_gen = DistractorGenerator()
        self._evaluator = evaluator or StubEvaluator()
        self._cfg = getattr(settings, 'ENGINE_CONFIG', {
            'DEFAULT_QUESTION_COUNT': 10,
            'MCQ_OPTIONS_COUNT': 4,
            'TIMER_SECONDS_PER_QUESTION': 90,
            'DESCRIPTIVE_TIMER_SECONDS': 3600,
        })

    # ── Public API ────────────────────────────────────────────────────────────

    def get_catalogue(self) -> Dict[str, Any]:
        """Return the available standards and their subjects for the frontend."""
        return {
            'standards': [
                {
                    'id': std,
                    'label': f"Class {std}",
                    'subjects': subjects,
                }
                for std, subjects in SUBJECT_CATALOGUE.items()
            ]
        }

    def generate(
        self,
        standard: str,
        subject: str,
        mode: str = 'mcq',
        question_count: int = None,
    ) -> Dict[str, Any]:
        """
        Generate a complete question set and return a JSON-ready dict.

        Args:
            standard:        '10th' | '11th' | '12th'
            subject:         e.g. 'science', 'physics'
            mode:            'mcq' | 'descriptive'
            question_count:  Number of questions (defaults to ENGINE_CONFIG value)

        Returns:
            Structured dict ready to be serialised with JsonResponse.

        Raises:
            ValueError:       for invalid mode or standard.
            FileNotFoundError: if no KB file exists for the subject.
        """
        mode = mode.lower()
        if mode not in ('mcq', 'descriptive'):
            raise ValueError(f"Invalid mode '{mode}'. Must be 'mcq' or 'descriptive'.")

        q_count = question_count or self._cfg.get('DEFAULT_QUESTION_COUNT', 10)

        # ── Step 1: Load knowledge base ───────────────────────────────────────
        topics: List[TopicData] = self._kb.load(standard, subject)
        if not topics:
            raise ValueError(f"No topics found for {standard}/{subject}.")

        # ── Step 2: Allocate question quotas ──────────────────────────────────
        weighted_topics: List[WeightedTopic] = self._weightage.allocate(
            topics, standard, subject, q_count
        )

        # ── Step 3: Generate questions ────────────────────────────────────────
        repeater = RepeaterControl()
        frame_selector = FrameSelector(mode=mode)
        questions: List[Dict[str, Any]] = []

        for wt in weighted_topics:
            topic_questions = self._generate_for_topic(
                wt, mode, topics, frame_selector, repeater
            )
            questions.extend(topic_questions)

        # Shuffle so questions from different topics are interleaved
        random.shuffle(questions)
        # Re-index after shuffle
        for i, q in enumerate(questions, 1):
            q['number'] = i

        # ── Step 4: Build payload ─────────────────────────────────────────────
        timer = (
            q_count * self._cfg.get('TIMER_SECONDS_PER_QUESTION', 90)
            if mode == 'mcq'
            else self._cfg.get('DESCRIPTIVE_TIMER_SECONDS', 3600)
        )

        return {
            'exam_id': str(uuid.uuid4()),
            'standard': standard,
            'subject': subject.title(),
            'mode': mode,
            'total_questions': len(questions),
            'timer_seconds': timer,
            'questions': questions,
            'metadata': {
                'topics_covered': [wt.topic.topic_name for wt in weighted_topics],
                'evaluator': self._evaluator.name if mode == 'descriptive' else None,
                'engine_version': '1.0.0-phase1',
            },
        }

    def evaluate_descriptive_submission(
        self,
        submission_id: str,
        answers: List[Dict[str, Any]],
        student_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate a submitted descriptive test.

        Args:
            submission_id: UUID of the test session.
            answers:       List of dicts from the frontend: {question_id, question_text,
                           student_response, keywords_expected, max_marks}.
            student_id:    Optional student identifier.

        Returns:
            Serialisable EvaluationReport dict.
        """
        student_answers = [
            StudentAnswer(
                question_id=a.get('question_id', str(uuid.uuid4())),
                question_text=a.get('question_text', ''),
                student_response=a.get('student_response', ''),
                keywords_expected=a.get('keywords_expected', []),
                max_marks=a.get('max_marks', 5),
            )
            for a in answers
        ]

        report: EvaluationReport = self._evaluator.evaluate_submission(
            submission_id=submission_id,
            answers=student_answers,
            student_id=student_id,
        )

        return self._serialise_report(report)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _generate_for_topic(
        self,
        wt: WeightedTopic,
        mode: str,
        all_topics: List[TopicData],
        frame_selector: FrameSelector,
        repeater: RepeaterControl,
    ) -> List[Dict[str, Any]]:
        """Generate question_quota questions for a single weighted topic."""
        questions = []
        topic = wt.topic
        attempts = 0
        max_attempts = wt.question_quota * 4   # safety limit

        while len(questions) < wt.question_quota and attempts < max_attempts:
            attempts += 1

            # ── Pick keywords ─────────────────────────────────────────────────
            pair = repeater.pick_two_unused_keywords(topic.keywords)
            if pair:
                kw1, kw2 = pair
                frame = frame_selector.pick(
                    keyword_type='comparison',
                    requires_two=True,
                )
                if frame is None:
                    kw2 = None
                    frame = frame_selector.pick(requires_two=False)
            else:
                kw1 = repeater.pick_unused_keyword(topic.keywords)
                if kw1 is None:
                    # Exhausted unique keywords for this topic
                    break
                kw2 = None
                frame = frame_selector.pick(requires_two=False)

            if frame is None:
                continue

            # ── Render question text ──────────────────────────────────────────
            question_text = frame.render(kw1, kw2)

            if repeater.is_question_duplicate(question_text):
                continue

            # ── Mark used ─────────────────────────────────────────────────────
            repeater.mark_keyword_used(kw1)
            if kw2:
                repeater.mark_keyword_used(kw2)
            repeater.mark_question_used(question_text)

            # ── Build question dict ────────────────────────────────────────────
            q_id = str(uuid.uuid4())

            if mode == 'mcq':
                q_dict = self._build_mcq(
                    q_id, question_text, kw1, topic, all_topics, frame
                )
            else:
                q_dict = self._build_descriptive(
                    q_id, question_text, kw1, kw2, frame
                )

            questions.append(q_dict)

        return questions

    def _build_mcq(
        self,
        q_id: str,
        question_text: str,
        correct_keyword: str,
        source_topic: TopicData,
        all_topics: List[TopicData],
        frame,
    ) -> Dict[str, Any]:
        """Assemble a complete MCQ question dict with shuffled options."""
        n_options = self._cfg.get('MCQ_OPTIONS_COUNT', 4)
        distractors = self._distractor_gen.get_distractors(
            correct_keyword, source_topic, all_topics, n=n_options - 1
        )

        # Build options list and shuffle
        correct_display = correct_keyword.title()
        options = [correct_display] + distractors
        random.shuffle(options)
        correct_index = options.index(correct_display)

        return {
            'id': q_id,
            'number': 0,   # filled in after shuffle
            'type': 'mcq',
            'text': question_text,
            'options': options,
            'correct_index': correct_index,
            'topic': source_topic.topic_name,
            'bloom_level': frame.bloom_level,
            'difficulty': frame.difficulty,
            'keywords_expected': [correct_keyword],
            'marks': 1,
        }

    def _build_descriptive(
        self,
        q_id: str,
        question_text: str,
        kw1: str,
        kw2: Optional[str],
        frame,
    ) -> Dict[str, Any]:
        """Assemble a descriptive question dict."""
        marks_map = {'easy': 2, 'medium': 5, 'hard': 8}
        marks = marks_map.get(frame.difficulty, 5)

        keywords = [kw1]
        if kw2:
            keywords.append(kw2)

        return {
            'id': q_id,
            'number': 0,
            'type': 'descriptive',
            'text': question_text,
            'bloom_level': frame.bloom_level,
            'difficulty': frame.difficulty,
            'keywords_expected': keywords,
            'marks': marks,
            'word_limit': 150 if marks <= 2 else 300,
        }

    @staticmethod
    def _serialise_report(report: EvaluationReport) -> Dict[str, Any]:
        """Convert EvaluationReport dataclass to a JSON-friendly dict."""
        return {
            'submission_id': report.submission_id,
            'student_id': report.student_id,
            'total_questions': report.total_questions,
            'overall_status': report.overall_status,
            'total_marks_awarded': report.total_marks_awarded,
            'total_max_marks': report.total_max_marks,
            'evaluated_by': report.evaluated_by,
            'results': [
                {
                    'question_id': r.question_id,
                    'status': r.status,
                    'marks_awarded': r.marks_awarded,
                    'max_marks': r.max_marks,
                    'feedback': r.feedback,
                    'keyword_hits': r.keyword_hits,
                    'keyword_misses': r.keyword_misses,
                    'confidence': r.confidence,
                }
                for r in report.results
            ],
        }
