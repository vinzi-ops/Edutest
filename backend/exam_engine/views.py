"""
views.py  —  exam_engine Django API Views
──────────────────────────────────────────
All views are function-based, CSRF-exempt (stateless JSON API), and return
structured JsonResponse payloads to the vanilla JS frontend.

Endpoints:
    GET  /api/exam/catalogue/         →  available standards & subjects
    POST /api/exam/generate/          →  generate a question set
    POST /api/exam/submit/mcq/        →  score and record an MCQ submission
    POST /api/exam/submit/descriptive/→  accept and evaluate a descriptive submission
    POST /api/exam/upload/pdf/        →  handle answer PDF upload (descriptive mode)
"""

import json
import uuid
import logging
from pathlib import Path

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings

from exam_engine.core.engine import ExamEngine

logger = logging.getLogger(__name__)

# Singleton engine instance (constructed once, reused across requests)
_engine = ExamEngine()


def _json_body(request) -> dict:
    """Safely parse JSON from request body."""
    try:
        return json.loads(request.body.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _error(message: str, status: int = 400) -> JsonResponse:
    """Standardised error response."""
    return JsonResponse({'success': False, 'error': message}, status=status)


# ─── Catalogue ────────────────────────────────────────────────────────────────

@require_http_methods(['GET'])
def catalogue(request):
    """
    Return available standards and subjects to power the frontend select screens.

    GET /api/exam/catalogue/
    Response:
        { standards: [{ id, label, subjects: [{ id, label, icon }] }] }
    """
    try:
        data = _engine.get_catalogue()
        return JsonResponse({'success': True, **data})
    except Exception as exc:
        logger.exception("Catalogue fetch failed: %s", exc)
        return _error("Failed to load catalogue.", 500)


# ─── Generate Questions ────────────────────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST'])
def generate_questions(request):
    """
    Generate a question set for a given standard, subject, and mode.

    POST /api/exam/generate/
    Body:
        {
            "standard": "10th",
            "subject": "science",
            "mode": "mcq",           // or "descriptive"
            "question_count": 10     // optional
        }
    Response:
        { success: true, exam_id, standard, subject, mode,
          total_questions, timer_seconds, questions: [...], metadata: {...} }
    """
    body = _json_body(request)

    standard = body.get('standard', '').strip()
    subject   = body.get('subject', '').strip()
    mode      = body.get('mode', 'mcq').strip().lower()
    q_count   = body.get('question_count')

    if not standard or not subject:
        return _error("'standard' and 'subject' are required.")

    if mode not in ('mcq', 'descriptive'):
        return _error("'mode' must be 'mcq' or 'descriptive'.")

    try:
        if q_count is not None:
            q_count = int(q_count)
    except (ValueError, TypeError):
        return _error("'question_count' must be an integer.")

    try:
        payload = _engine.generate(
            standard=standard,
            subject=subject,
            mode=mode,
            question_count=q_count,
        )
        return JsonResponse({'success': True, **payload})

    except FileNotFoundError as exc:
        logger.warning("KB not found: %s", exc)
        return _error(str(exc), 404)
    except ValueError as exc:
        logger.warning("Engine ValueError: %s", exc)
        return _error(str(exc), 400)
    except Exception as exc:
        logger.exception("Question generation failed: %s", exc)
        return _error("Internal engine error. Check server logs.", 500)


# ─── Submit MCQ ───────────────────────────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST'])
def submit_mcq(request):
    """
    Score an MCQ submission.

    POST /api/exam/submit/mcq/
    Body:
        {
            "exam_id": "<uuid>",
            "answers": [
                { "question_id": "<uuid>", "selected_index": 2,
                  "correct_index": 2, "marks": 1 },
                ...
            ]
        }
    Response:
        { success, exam_id, score, total, percentage,
          correct_count, wrong_count, unattempted_count,
          result_detail: [...] }
    """
    body = _json_body(request)
    exam_id = body.get('exam_id', str(uuid.uuid4()))
    answers = body.get('answers', [])

    if not answers:
        return _error("'answers' list is required.")

    correct = wrong = unattempted = 0
    total_marks = 0
    detail = []

    for ans in answers:
        selected = ans.get('selected_index')
        correct_idx = ans.get('correct_index')
        marks_per_q = ans.get('marks', 1)
        total_marks += marks_per_q

        if selected is None:
            unattempted += 1
            earned = 0
            outcome = 'unattempted'
        elif selected == correct_idx:
            correct += 1
            earned = marks_per_q
            outcome = 'correct'
        else:
            wrong += 1
            earned = 0
            outcome = 'wrong'

        detail.append({
            'question_id': ans.get('question_id'),
            'outcome': outcome,
            'earned_marks': earned,
        })

    score = sum(d['earned_marks'] for d in detail)
    percentage = round((score / total_marks * 100), 1) if total_marks else 0

    return JsonResponse({
        'success': True,
        'exam_id': exam_id,
        'score': score,
        'total': total_marks,
        'percentage': percentage,
        'correct_count': correct,
        'wrong_count': wrong,
        'unattempted_count': unattempted,
        'result_detail': detail,
    })


# ─── Submit Descriptive ───────────────────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST'])
def submit_descriptive(request):
    """
    Accept and evaluate a descriptive test submission.

    POST /api/exam/submit/descriptive/
    Body (multipart-safe—answers sent as JSON field):
        {
            "submission_id": "<uuid>",
            "student_id": "<optional>",
            "answers": [
                { "question_id": "<uuid>", "question_text": "...",
                  "student_response": "...", "keywords_expected": [...],
                  "max_marks": 5 }
            ]
        }
    Response:
        Serialised EvaluationReport
    """
    body = _json_body(request)
    submission_id = body.get('submission_id', str(uuid.uuid4()))
    student_id    = body.get('student_id')
    answers       = body.get('answers', [])

    if not answers:
        return _error("'answers' list is required.")

    try:
        report = _engine.evaluate_descriptive_submission(
            submission_id=submission_id,
            answers=answers,
            student_id=student_id,
        )
        return JsonResponse({'success': True, **report})
    except Exception as exc:
        logger.exception("Descriptive evaluation failed: %s", exc)
        return _error("Evaluation failed. Check server logs.", 500)


# ─── PDF Upload ───────────────────────────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST'])
def upload_pdf(request):
    """
    Handle PDF answer sheet upload for descriptive mode.

    POST /api/exam/upload/pdf/
    Form-data:
        pdf_file:       The uploaded PDF file
        submission_id:  UUID linking this PDF to a submission

    Saves file to MEDIA_ROOT/submissions/<submission_id>/answers.pdf
    """
    pdf_file = request.FILES.get('pdf_file')
    submission_id = request.POST.get('submission_id', str(uuid.uuid4()))

    if pdf_file is None:
        return _error("No PDF file provided.")

    if not pdf_file.name.endswith('.pdf'):
        return _error("Only PDF files are accepted.")

    # Max 20 MB
    max_size = 20 * 1024 * 1024
    if pdf_file.size > max_size:
        return _error("File size exceeds 20 MB limit.")

    save_dir = Path(settings.MEDIA_ROOT) / 'submissions' / submission_id
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / 'answers.pdf'

    try:
        with open(save_path, 'wb') as f:
            for chunk in pdf_file.chunks():
                f.write(chunk)
        logger.info("PDF saved: %s", save_path)
    except IOError as exc:
        logger.exception("PDF save failed: %s", exc)
        return _error("Failed to save uploaded file.", 500)

    return JsonResponse({
        'success': True,
        'submission_id': submission_id,
        'file_path': str(save_path.relative_to(settings.MEDIA_ROOT)),
        'message': 'PDF uploaded successfully.',
    })
