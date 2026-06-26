"""
descriptive_evaluator.py
────────────────────────
PHASE 2 INTEGRATION POINT — Abstract interface for descriptive answer evaluation.

This module defines the contract that all evaluator implementations must satisfy.
In Phase 1, a StubEvaluator is used that marks everything as "pending review."
In Phase 2, replace or extend with:
    - RuleBasedEvaluator  (keyword matching, sentence count, grammar checks)
    - LocalNLPEvaluator   (using spaCy, sentence-transformers — no API keys)
    - ClaudeAPIEvaluator  (Anthropic API-backed — optional, key required)
    - CustomModelEvaluator (fine-tuned local transformer model)

To activate a Phase 2 evaluator, inject it into the ExamEngine via:
    engine = ExamEngine(evaluator=LocalNLPEvaluator())

No changes to views.py, engine.py, or the frontend are needed.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict


# ─── Data Contracts ───────────────────────────────────────────────────────────

@dataclass
class StudentAnswer:
    """Represents a single student descriptive answer submission."""
    question_id: str
    question_text: str
    student_response: str         # typed text
    pdf_path: Optional[str] = None  # path to uploaded PDF (if any)
    keywords_expected: List[str] = field(default_factory=list)  # hint for evaluator
    max_marks: int = 5


@dataclass
class EvaluationResult:
    """
    The structured result of evaluating one descriptive answer.

    In Phase 1 (stub): marks_awarded = None, status = 'pending'
    In Phase 2 (AI):   marks_awarded is populated, feedback is detailed.
    """
    question_id: str
    status: str                   # 'pending' | 'evaluated' | 'error'
    marks_awarded: Optional[float] = None
    max_marks: int = 5
    feedback: Optional[str] = None
    keyword_hits: List[str] = field(default_factory=list)   # matched expected keywords
    keyword_misses: List[str] = field(default_factory=list) # missing expected keywords
    confidence: float = 0.0       # evaluator confidence 0.0–1.0
    evaluator_name: str = 'stub'


@dataclass
class EvaluationReport:
    """Aggregated evaluation report for an entire descriptive test submission."""
    submission_id: str
    student_id: Optional[str]
    total_questions: int
    results: List[EvaluationResult] = field(default_factory=list)
    total_marks_awarded: Optional[float] = None
    total_max_marks: int = 0
    overall_status: str = 'pending'  # 'pending' | 'evaluated'
    evaluated_by: str = 'stub'

    def finalise(self) -> None:
        """Compute aggregate totals after all results are added."""
        self.total_max_marks = sum(r.max_marks for r in self.results)
        awarded = [r.marks_awarded for r in self.results if r.marks_awarded is not None]
        if len(awarded) == len(self.results):
            self.total_marks_awarded = sum(awarded)
            self.overall_status = 'evaluated'
        else:
            self.overall_status = 'pending'


# ─── Abstract Evaluator Interface ────────────────────────────────────────────

class DescriptiveEvaluator(ABC):
    """
    Abstract base class for descriptive answer evaluators.

    All Phase 2 evaluators MUST inherit from this class and implement
    `evaluate_answer` and `evaluate_submission`.

    The ExamEngine calls `evaluate_submission` after a descriptive test is
    submitted. The return value (EvaluationReport) is serialised to JSON
    and sent to the frontend.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable evaluator name (used in logs and result metadata)."""

    @abstractmethod
    def evaluate_answer(self, answer: StudentAnswer) -> EvaluationResult:
        """
        Evaluate a single descriptive answer.

        Args:
            answer: StudentAnswer dataclass with question text, student response,
                    expected keywords, PDF path, and max marks.

        Returns:
            EvaluationResult with marks, feedback, and keyword analysis.
        """

    @abstractmethod
    def evaluate_submission(
        self,
        submission_id: str,
        answers: List[StudentAnswer],
        student_id: Optional[str] = None,
    ) -> EvaluationReport:
        """
        Evaluate a full descriptive test submission.

        Args:
            submission_id: Unique identifier for this submission.
            answers:       List of all StudentAnswer objects in the test.
            student_id:    Optional student identifier for personalised feedback.

        Returns:
            EvaluationReport aggregating all individual results.
        """


# ─── Phase 1 Stub Implementation ─────────────────────────────────────────────

class StubEvaluator(DescriptiveEvaluator):
    """
    Phase 1 placeholder evaluator.

    Marks all descriptive answers as 'pending review' without scoring.
    Teachers review submissions manually via the Django admin panel.

    Replace with a real evaluator in Phase 2.
    """

    @property
    def name(self) -> str:
        return 'StubEvaluator-Phase1'

    def evaluate_answer(self, answer: StudentAnswer) -> EvaluationResult:
        return EvaluationResult(
            question_id=answer.question_id,
            status='pending',
            marks_awarded=None,
            max_marks=answer.max_marks,
            feedback=(
                "Your answer has been received and is awaiting teacher review. "
                "Results will be published within 24 hours."
            ),
            keyword_hits=[],
            keyword_misses=answer.keywords_expected,
            confidence=0.0,
            evaluator_name=self.name,
        )

    def evaluate_submission(
        self,
        submission_id: str,
        answers: List[StudentAnswer],
        student_id: Optional[str] = None,
    ) -> EvaluationReport:
        results = [self.evaluate_answer(a) for a in answers]
        report = EvaluationReport(
            submission_id=submission_id,
            student_id=student_id,
            total_questions=len(answers),
            results=results,
            evaluated_by=self.name,
        )
        report.finalise()
        return report


# ─── Phase 2 Template (to be implemented) ────────────────────────────────────

class RuleBasedEvaluator(DescriptiveEvaluator):
    """
    PHASE 2 TEMPLATE — Rule-based keyword-matching evaluator.

    Award marks proportional to the percentage of expected keywords found in
    the student's answer, with bonuses for sentence length and coherence.

    TODO in Phase 2:
        - Implement `evaluate_answer` with keyword overlap scoring
        - Add grammar checker (language-tool-python, no API)
        - Add sentence count / word count thresholds
        - Add synonym expansion using NLTK WordNet
    """

    @property
    def name(self) -> str:
        return 'RuleBasedEvaluator-Phase2'

    def evaluate_answer(self, answer: StudentAnswer) -> EvaluationResult:
        # ── PLACEHOLDER: Keyword overlap scoring ─────────────────────────────
        response_lower = answer.student_response.lower()
        hits = [kw for kw in answer.keywords_expected if kw.lower() in response_lower]
        misses = [kw for kw in answer.keywords_expected if kw not in hits]

        if answer.keywords_expected:
            ratio = len(hits) / len(answer.keywords_expected)
        else:
            ratio = 0.5   # no keywords provided → give half marks

        marks = round(ratio * answer.max_marks, 1)

        return EvaluationResult(
            question_id=answer.question_id,
            status='evaluated',
            marks_awarded=marks,
            max_marks=answer.max_marks,
            feedback=self._generate_feedback(hits, misses, marks, answer.max_marks),
            keyword_hits=hits,
            keyword_misses=misses,
            confidence=0.65,   # rule-based confidence ceiling
            evaluator_name=self.name,
        )

    def evaluate_submission(
        self,
        submission_id: str,
        answers: List[StudentAnswer],
        student_id: Optional[str] = None,
    ) -> EvaluationReport:
        results = [self.evaluate_answer(a) for a in answers]
        report = EvaluationReport(
            submission_id=submission_id,
            student_id=student_id,
            total_questions=len(answers),
            results=results,
            evaluated_by=self.name,
        )
        report.finalise()
        return report

    @staticmethod
    def _generate_feedback(
        hits: List[str], misses: List[str], marks: float, max_marks: int
    ) -> str:
        lines = [f"Score: {marks}/{max_marks}"]
        if hits:
            lines.append(f"Good coverage of: {', '.join(hits[:5])}.")
        if misses:
            lines.append(f"Consider also including: {', '.join(misses[:5])}.")
        return ' '.join(lines)
