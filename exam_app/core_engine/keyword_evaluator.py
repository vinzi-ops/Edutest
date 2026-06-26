"""
exam_app/core_engine/keyword_evaluator.py

PHASE B — Core Evaluation Engine.
This is the module that actually scores a student's PDF answer sheet.
It ties together every other Phase B module into one pipeline:

    PDF file
       │  pdf_extractor.py
       ▼
    Raw text
       │  answer_segmenter.py
       ▼
    Per-question text chunks
       │  answer_preprocessor.py + synonym_expander.py
       ▼
    Token-level keyword matching
       │  Bloom-level-aware scoring
       ▼
    Per-question scores + overall result

No AI API is used anywhere in this pipeline — it is 100% local,
deterministic, and free to run.

Scoring philosophy:
  Rather than requiring 100% of expected keywords for full marks
  (which would be unreasonably strict — no student names every single
  term), each Bloom's Taxonomy level has its own "coverage target".
  Recall questions expect more literal keyword coverage; Analyse
  questions expect less literal coverage but reward conceptual breadth.
  Reaching the target coverage earns full marks for that component.
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from django.conf import settings

from .pdf_extractor       import extract_text_from_pdf, ExtractionResult
from .answer_segmenter    import segment_answers, is_labelled_mode
from .answer_preprocessor import clean_answer_text, word_count
from .synonym_expander    import expand_keyword_list, get_stem

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Bloom's Taxonomy coverage targets.
# Lower target = more lenient (harder questions need less literal overlap
# because the answer is judged more on reasoning than term-matching).
# ---------------------------------------------------------------------------
_BLOOM_COVERAGE_TARGET = {
    'recall':     0.80,
    'understand': 0.65,
    'apply':      0.55,
    'analyse':    0.50,
    'evaluate':   0.50,
}
_DEFAULT_COVERAGE_TARGET = 0.70

# Length heuristic thresholds (in raw word count of the answer segment)
_SHORT_ANSWER_WORDS    = 20   # below this → penalty
_ADEQUATE_ANSWER_WORDS = 80   # above this → small bonus


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class QuestionEvaluation:
    """Evaluation result for a single descriptive question."""
    question_id:      int
    question_text:    str
    bloom_level:       str
    max_marks:         float
    score:             float
    coverage_pct:      float
    found_keywords:    List[str] = field(default_factory=list)
    missing_keywords:  List[str] = field(default_factory=list)
    feedback:          str       = ''
    word_count:        int       = 0

    def to_dict(self) -> Dict:
        return {
            'question_id':     self.question_id,
            'question_text':   self.question_text,
            'bloom_level':     self.bloom_level,
            'max_marks':       self.max_marks,
            'score':           self.score,
            'coverage_pct':    self.coverage_pct,
            'found_keywords':  self.found_keywords,
            'missing_keywords': self.missing_keywords,
            'feedback':        self.feedback,
            'word_count':      self.word_count,
        }


@dataclass
class SubmissionEvaluation:
    """Aggregate evaluation result for the whole PDF submission."""
    success:          bool
    total_score:      float = 0.0
    total_marks:      float = 0.0
    percentage:       float = 0.0
    grade:            str   = '—'
    used_labelled_mode: bool = False
    is_scanned_pdf:   bool  = False
    ocr_used:         bool  = False              # Phase 3: True if OCR was needed
    ocr_confidence:   Optional[float] = None      # Phase 3: 0-100, None if not OCR
    needs_review:     bool  = False               # Phase 3: True → route to teacher
    review_reason:    str   = ''                  # Phase 3: why it was flagged
    overall_feedback: str   = ''
    question_results: List[QuestionEvaluation] = field(default_factory=list)
    error_message:    Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            'success':            self.success,
            'total_score':        self.total_score,
            'total_marks':        self.total_marks,
            'percentage':         self.percentage,
            'grade':              self.grade,
            'used_labelled_mode': self.used_labelled_mode,
            'is_scanned_pdf':     self.is_scanned_pdf,
            'ocr_used':           self.ocr_used,
            'ocr_confidence':     self.ocr_confidence,
            'needs_review':       self.needs_review,
            'review_reason':      self.review_reason,
            'overall_feedback':   self.overall_feedback,
            'question_results':   [q.to_dict() for q in self.question_results],
            'error_message':      self.error_message,
        }


def _letter_grade(percentage: float) -> str:
    if percentage >= 90: return 'A+'
    if percentage >= 80: return 'A'
    if percentage >= 70: return 'B'
    if percentage >= 60: return 'C'
    if percentage >= 50: return 'D'
    return 'F'


def _score_one_question(question: Dict, answer_text: str,
                        is_global_mode: bool) -> QuestionEvaluation:
    """
    Score a single question against its answer text segment.

    Args:
        question:       one question dict from questions_json, expected
                        to contain 'source_keyword' and 'related_keywords'
                        (added by engine.py in Phase B)
        answer_text:    the text segment believed to answer this question
        is_global_mode: True if segmentation fell back to whole-document
                        matching (affects whether we trust the length
                        heuristic — see note below)
    """
    marks       = question.get('marks', 5)
    bloom_level = question.get('bloom_level', 'understand')
    raw_keywords = [question.get('source_keyword', '')] + \
                   question.get('related_keywords', [])
    raw_keywords = [k for k in raw_keywords if k]

    # Expand expected keywords into their synonym families, then tokenise
    # every phrase into individual normalised words for matching.
    expanded_phrases = expand_keyword_list(raw_keywords, max_synonyms_each=4)
    expected_tokens = set()
    for phrase in expanded_phrases:
        expected_tokens |= clean_answer_text(phrase)
    # Always include the raw (unexpanded) keyword tokens too, in case
    # WordNet had no entry for a technical term (common in science).
    for kw in raw_keywords:
        expected_tokens |= clean_answer_text(kw)

    student_tokens = clean_answer_text(answer_text)

    # Direct token overlap
    found_direct = expected_tokens & student_tokens

    # Stem-based catch for morphological variants not caught directly
    remaining = expected_tokens - found_direct
    found_stem = set()
    for exp_tok in remaining:
        exp_stem = get_stem(exp_tok)
        for stu_tok in student_tokens:
            if get_stem(stu_tok) == exp_stem and len(exp_tok) > 3:
                found_stem.add(exp_tok)
                break

    found   = found_direct | found_stem
    missing = expected_tokens - found

    coverage = len(found) / max(len(expected_tokens), 1)

    # Normalise coverage against the Bloom-level target so reaching the
    # target (not 100%) earns full marks for the coverage component.
    target = _BLOOM_COVERAGE_TARGET.get(bloom_level, _DEFAULT_COVERAGE_TARGET)
    normalized_coverage = min(coverage / target, 1.0)

    # Length heuristic — only meaningful in labelled mode, where the
    # answer segment genuinely corresponds to just this one question.
    # In global fallback mode, every question shares the entire document
    # length, so applying the heuristic there would unfairly reward
    # every question regardless of actual relevance.
    wc = word_count(answer_text)
    if is_global_mode:
        length_factor = 1.0
    elif wc < _SHORT_ANSWER_WORDS:
        length_factor = 0.5
    elif wc > _ADEQUATE_ANSWER_WORDS:
        length_factor = 1.1
    else:
        length_factor = 1.0

    raw_score   = normalized_coverage * length_factor * marks
    final_score = round(min(raw_score, marks), 2)
    coverage_pct = round(coverage * 100, 1)

    # Build human-readable feedback
    feedback_parts = []
    if coverage_pct >= 75:
        feedback_parts.append("Strong coverage of the key concepts expected here.")
    elif coverage_pct >= 50:
        feedback_parts.append("Reasonable attempt — some key concepts were addressed.")
    else:
        feedback_parts.append("This answer is missing several key concepts.")

    if missing:
        shown_missing = sorted(missing)[:5]
        feedback_parts.append(f"Consider including: {', '.join(shown_missing)}.")

    if not is_global_mode and wc < _SHORT_ANSWER_WORDS:
        feedback_parts.append(
            f"Your answer is quite short ({wc} words) — "
            f"board exams typically expect more detail for {marks} marks."
        )

    return QuestionEvaluation(
        question_id      = question['id'],
        question_text    = question['text'],
        bloom_level      = bloom_level,
        max_marks        = marks,
        score            = final_score,
        coverage_pct     = coverage_pct,
        found_keywords   = sorted(found),
        missing_keywords = sorted(missing),
        feedback         = ' '.join(feedback_parts),
        word_count       = wc,
    )


def evaluate_pdf_submission(questions: List[Dict],
                            pdf_file_path: str) -> SubmissionEvaluation:
    """
    Main entry point — evaluates an entire PDF submission against the
    full list of questions from the test session.

    Args:
        questions:      the 'questions' list from TestSession.questions_json
                        (each dict must include 'source_keyword' and
                        'related_keywords', added by engine.py)
        pdf_file_path:  absolute path to the uploaded PDF on disk

    Returns:
        SubmissionEvaluation with per-question scores and an overall
        summary. If the PDF could not be read (e.g. it's a scanned
        image with no text layer), `success` is False and the
        submission should be routed to manual teacher review instead.
    """
    extraction: ExtractionResult = extract_text_from_pdf(pdf_file_path)

    if not extraction.success:
        return SubmissionEvaluation(
            success        = False,
            is_scanned_pdf = extraction.is_scanned,
            overall_feedback = extraction.error_message or
                               "Could not extract text from this PDF.",
            error_message  = extraction.error_message,
        )

    question_ids = [q['id'] for q in questions]
    segments     = segment_answers(extraction.text, question_ids)
    labelled     = is_labelled_mode(segments)

    question_results = []
    for q in questions:
        answer_text = segments.get(q['id'], extraction.text)
        result = _score_one_question(
            question       = q,
            answer_text    = answer_text,
            is_global_mode = not labelled,
        )
        question_results.append(result)

    total_score = round(sum(r.score for r in question_results), 2)
    total_marks = round(sum(r.max_marks for r in question_results), 2)
    percentage  = round((total_score / max(total_marks, 1)) * 100, 2)
    grade       = _letter_grade(percentage)

    overall_parts = [
        f"Evaluated {len(question_results)} question(s) — "
        f"{total_score}/{total_marks} marks ({percentage}%)."
    ]
    if not labelled:
        overall_parts.append(
            "Note: your answers weren't clearly labelled with question "
            "numbers (e.g. 'Q1', 'Q2'), so scoring is based on matching "
            "concepts across your entire submission rather than precise "
            "question-by-question evaluation. Label your answers next "
            "time for more accurate results."
        )
    if extraction.ocr_used:
        overall_parts.append(
            f"Note: this PDF appeared to be a scan or photo, so text "
            f"was extracted using OCR (optical character recognition) "
            f"rather than read directly. OCR confidence for this "
            f"document was {extraction.ocr_confidence}%, so accuracy "
            f"may vary, especially for handwriting and mathematical "
            f"notation."
        )

    # ── PHASE 3: Two-tier review decision ──────────────────────────────
    # A submission is flagged for teacher review if EITHER signal fires.
    # The two signals are checked independently and the reasons are
    # combined, so a teacher opening a flagged submission immediately
    # knows WHY the engine wasn't confident in this result.
    review_threshold = getattr(
        settings, 'DESCRIPTIVE_REVIEW_THRESHOLD_PERCENT', 35
    )
    ocr_threshold = getattr(
        settings, 'OCR_CONFIDENCE_THRESHOLD', 70
    )

    needs_review   = False
    review_reasons = []

    if percentage < review_threshold:
        needs_review = True
        review_reasons.append(
            f"Auto-evaluated score ({percentage}%) is below the "
            f"review threshold ({review_threshold}%)."
        )

    if (extraction.ocr_used
            and extraction.ocr_confidence is not None
            and extraction.ocr_confidence < ocr_threshold):
        needs_review = True
        review_reasons.append(
            f"OCR confidence ({extraction.ocr_confidence}%) is below "
            f"the reliability threshold ({ocr_threshold}%) — "
            f"handwriting may have been misread, so this score "
            f"cannot be fully trusted without a human check."
        )

    review_reason = ' '.join(review_reasons)

    return SubmissionEvaluation(
        success            = True,
        total_score        = total_score,
        total_marks        = total_marks,
        percentage         = percentage,
        grade              = grade,
        used_labelled_mode = labelled,
        is_scanned_pdf     = extraction.is_scanned,
        ocr_used           = extraction.ocr_used,
        ocr_confidence     = extraction.ocr_confidence,
        needs_review       = needs_review,
        review_reason      = review_reason,
        overall_feedback   = ' '.join(overall_parts),
        question_results   = question_results,
    )
