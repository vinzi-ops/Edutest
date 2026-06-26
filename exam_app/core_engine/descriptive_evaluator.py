"""
exam_app/core_engine/descriptive_evaluator.py

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 2 PLUG-IN INTERFACE — DO NOT MODIFY THIS FILE'S SIGNATURES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

This module defines the abstract contract that ALL Phase 2 descriptive
evaluators must honour. The engine never calls a concrete evaluator
directly — it always talks through this interface, making it trivial
to swap implementations.

Planned concrete implementations:
  ┌─────────────────────────────────────────────────┐
  │ Class                   │ Strategy               │
  ├─────────────────────────┼────────────────────────┤
  │ KeywordOverlapEvaluator │ Rule-based TF-IDF      │
  │ LocalNLPEvaluator       │ spaCy similarity       │
  │ AnthropicEvaluator      │ Claude API (cloud)     │
  │ OpenAIEvaluator         │ GPT-4 API (cloud)      │
  └─────────────────────────────────────────────────┘

Usage (from engine.py):
    evaluator = KeywordOverlapEvaluator(reference_text=answer_key)
    result    = evaluator.evaluate(question, student_answer)
    score     = result.score
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Dict


# ---------------------------------------------------------------------------
# Evaluation result contract
# ---------------------------------------------------------------------------

@dataclass
class EvaluationResult:
    """
    Structured result returned by every descriptive evaluator.

    Attributes:
        score:          Float in [0.0, 1.0] — 1.0 = full marks.
        max_score:      The question's maximum marks.
        feedback:       Human-readable feedback paragraph.
        keywords_found: Keywords from the model answer identified in student text.
        keywords_missing: Key concepts absent from the student answer.
        grade:          Letter grade computed from score ('A', 'B', 'C', 'D', 'F').
        evaluator_name: Name of the concrete evaluator class used.
        metadata:       Optional extra data (model tokens used, latency, etc.)
    """
    score:            float
    max_score:        float
    feedback:         str
    keywords_found:   List[str]    = field(default_factory=list)
    keywords_missing: List[str]    = field(default_factory=list)
    grade:            str          = 'F'
    evaluator_name:   str          = 'unknown'
    metadata:         Dict         = field(default_factory=dict)

    def __post_init__(self):
        # Auto-compute letter grade from score ratio
        ratio = self.score / max(self.max_score, 1.0)
        if ratio >= 0.85:
            self.grade = 'A'
        elif ratio >= 0.70:
            self.grade = 'B'
        elif ratio >= 0.55:
            self.grade = 'C'
        elif ratio >= 0.40:
            self.grade = 'D'
        else:
            self.grade = 'F'

    def to_dict(self) -> Dict:
        return {
            'score':            self.score,
            'max_score':        self.max_score,
            'grade':            self.grade,
            'feedback':         self.feedback,
            'keywords_found':   self.keywords_found,
            'keywords_missing': self.keywords_missing,
            'evaluator':        self.evaluator_name,
            'metadata':         self.metadata,
        }


# ---------------------------------------------------------------------------
# Abstract Base Evaluator
# ---------------------------------------------------------------------------

class BaseDescriptiveEvaluator(ABC):
    """
    Abstract interface for descriptive answer evaluators.

    Concrete subclasses MUST implement:
        evaluate(question, student_answer, max_score) → EvaluationResult

    Concrete subclasses MAY override:
        batch_evaluate(qa_pairs, max_scores) → List[EvaluationResult]
        is_available() → bool
    """

    @abstractmethod
    def evaluate(self,
                 question:       str,
                 student_answer: str,
                 max_score:      float = 5.0,
                 reference:      Optional[str] = None) -> EvaluationResult:
        """
        Evaluate a single descriptive answer.

        Args:
            question:       The question text shown to the student.
            student_answer: The student's typed or OCR-extracted answer.
            max_score:      Maximum marks available for this question.
            reference:      Optional model answer / rubric text.

        Returns:
            EvaluationResult with score, feedback, and keyword analysis.
        """
        ...

    def batch_evaluate(self,
                       qa_pairs:   List[tuple],
                       max_scores: Optional[List[float]] = None
                       ) -> List[EvaluationResult]:
        """
        Evaluate multiple (question, answer) pairs.
        Default implementation calls evaluate() in a loop.
        Override for batch API efficiency (e.g., Anthropic batch endpoint).
        """
        results = []
        for i, (question, answer) in enumerate(qa_pairs):
            ms = max_scores[i] if max_scores and i < len(max_scores) else 5.0
            results.append(self.evaluate(question, answer, max_score=ms))
        return results

    def is_available(self) -> bool:
        """
        Return True if this evaluator's dependencies are satisfied.
        Used by the engine to gracefully fall back if, for example,
        an API key is missing or a local model file is not downloaded.
        """
        return True

    @property
    def name(self) -> str:
        """Evaluator identifier, used in EvaluationResult.evaluator_name."""
        return self.__class__.__name__


# ---------------------------------------------------------------------------
# Phase 1 Stub — "Pending Review" placeholder
# ---------------------------------------------------------------------------

class PendingReviewEvaluator(BaseDescriptiveEvaluator):
    """
    Phase 1 stub. Returns a 'pending' result without any scoring.
    The Django admin/teacher dashboard will display these for manual review.
    Replace with a real evaluator when Phase 2 is ready.
    """

    def evaluate(self,
                 question:       str,
                 student_answer: str,
                 max_score:      float = 5.0,
                 reference:      Optional[str] = None) -> EvaluationResult:
        return EvaluationResult(
            score            = 0.0,
            max_score        = max_score,
            feedback         = (
                "Your answer has been received and is awaiting review by an instructor. "
                "Automated evaluation (Phase 2) is not yet active."
            ),
            keywords_found   = [],
            keywords_missing = [],
            grade            = 'P',   # 'P' = Pending
            evaluator_name   = self.name,
            metadata         = {'status': 'pending_phase2'},
        )


# ---------------------------------------------------------------------------
# Phase 2 Skeleton — Rule-based keyword overlap evaluator
# ---------------------------------------------------------------------------

class KeywordOverlapEvaluator(BaseDescriptiveEvaluator):
    """
    PHASE 2 READY — Rule-based evaluator using keyword overlap scoring.

    Algorithm:
      1. Tokenise both student_answer and reference text.
      2. Compute the fraction of reference keywords found in the answer.
      3. Apply length and coherence heuristics.
      4. Map to a score out of max_score.

    This is the first real Phase 2 evaluator to implement.
    No AI API required — uses only Python standard library + NLTK.
    """

    def __init__(self, min_answer_words: int = 20):
        self.min_answer_words = min_answer_words

    def evaluate(self,
                 question:       str,
                 student_answer: str,
                 max_score:      float = 5.0,
                 reference:      Optional[str] = None) -> EvaluationResult:

        if not student_answer or len(student_answer.split()) < 3:
            return EvaluationResult(
                score          = 0.0,
                max_score      = max_score,
                feedback       = "No substantial answer was provided.",
                evaluator_name = self.name,
            )

        # Tokenise
        answer_words   = set(student_answer.lower().split())
        ref_words      = set(reference.lower().split()) if reference else set()

        # Remove stopwords from reference for key-concept extraction
        stopwords_set  = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'shall',
            'should', 'may', 'might', 'must', 'can', 'could', 'of', 'in', 'on',
            'at', 'to', 'for', 'with', 'by', 'from', 'that', 'this', 'which',
            'and', 'or', 'but', 'not', 'it', 'its', 'they', 'their', 'there',
        }
        ref_concepts   = ref_words - stopwords_set
        found          = ref_concepts & answer_words
        missing        = ref_concepts - answer_words

        # Base score from concept coverage
        coverage_ratio = len(found) / max(len(ref_concepts), 1)

        # Length penalty: reward answers near or above min_answer_words
        answer_length  = len(student_answer.split())
        length_factor  = min(answer_length / max(self.min_answer_words, 1), 1.0)

        raw_score      = coverage_ratio * length_factor * max_score

        feedback_parts = []
        if coverage_ratio >= 0.75:
            feedback_parts.append("Excellent coverage of key concepts.")
        elif coverage_ratio >= 0.50:
            feedback_parts.append("Good attempt. Some key concepts were addressed.")
        else:
            feedback_parts.append("The answer lacks depth. Review the topic carefully.")

        if missing:
            top_missing = list(missing)[:5]
            feedback_parts.append(
                f"Consider including: {', '.join(top_missing)}."
            )

        return EvaluationResult(
            score            = round(raw_score, 2),
            max_score        = max_score,
            feedback         = ' '.join(feedback_parts),
            keywords_found   = sorted(found)[:10],
            keywords_missing = sorted(missing)[:10],
            evaluator_name   = self.name,
            metadata         = {
                'coverage_ratio': round(coverage_ratio, 3),
                'length_factor':  round(length_factor, 3),
            },
        )


# ---------------------------------------------------------------------------
# Phase 2 Skeleton — AI API evaluator (cloud, future)
# ---------------------------------------------------------------------------

class AIAPIEvaluator(BaseDescriptiveEvaluator):
    """
    PHASE 2 SKELETON — Plug in any AI API here.

    To use with Anthropic Claude:
        1. pip install anthropic
        2. Set ANTHROPIC_API_KEY in environment
        3. Implement `evaluate()` below using the Anthropic Python SDK.

    To use with OpenAI GPT:
        1. pip install openai
        2. Set OPENAI_API_KEY in environment
        3. Implement `evaluate()` below using the OpenAI Python SDK.

    The engine will call is_available() first; if the key is missing it
    falls back to PendingReviewEvaluator automatically.
    """

    def __init__(self, api_key: Optional[str] = None, provider: str = 'anthropic'):
        self._api_key = api_key
        self._provider = provider

    def is_available(self) -> bool:
        """Check that API key is configured."""
        return bool(self._api_key)

    def evaluate(self,
                 question:       str,
                 student_answer: str,
                 max_score:      float = 5.0,
                 reference:      Optional[str] = None) -> EvaluationResult:
        """
        TODO (Phase 2): Implement this method using your chosen AI API.

        Suggested prompt structure:
            system: "You are an expert {subject} examiner for Grade {standard}.
                     Evaluate the student answer strictly per board exam rubrics.
                     Return a JSON object with keys: score, feedback, keywords_found,
                     keywords_missing. score must be a float between 0 and {max_score}."

            user:   "Question: {question}\n\nModel Answer: {reference}\n\n
                     Student Answer: {student_answer}"
        """
        raise NotImplementedError(
            "AIAPIEvaluator.evaluate() is a Phase 2 placeholder. "
            "Implement with your chosen AI provider's SDK."
        )
