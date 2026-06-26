"""
exam_app/views.py

Django view layer for the Online Test Platform.
Handles:
  - SPA entry point (index)
  - API: subjects, question generation, MCQ submission,
         descriptive submission, PDF receipt generation
"""

import json
import logging
from datetime import datetime

from django.shortcuts     import render
from django.http          import JsonResponse, HttpResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf          import settings
from django.utils         import timezone

from .models               import TestSession, MCQSubmission, DescriptiveSubmission
from .core_engine.engine   import run_engine, get_subjects_for_standard
from .core_engine.keyword_evaluator import evaluate_pdf_submission

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _json_error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({'status': 'error', 'message': message}, status=status)


def _json_ok(data: dict) -> JsonResponse:
    return JsonResponse({'status': 'ok', **data})


# ---------------------------------------------------------------------------
# SPA Entry Point
# ---------------------------------------------------------------------------

def index(request):
    """Serve the single-page application shell."""
    return render(request, 'index.html')


# ---------------------------------------------------------------------------
# API: Subject catalogue
# ---------------------------------------------------------------------------

@require_http_methods(['GET'])
def api_subjects(request, standard: str):
    """
    GET /api/subjects/<standard>/
    Returns available subjects for a given standard (10, 11, 12).
    """
    if standard not in ('10', '11', '12'):
        return _json_error('Standard must be 10, 11, or 12.', status=400)

    subjects = get_subjects_for_standard(standard)
    return _json_ok({'standard': standard, 'subjects': subjects})


# ---------------------------------------------------------------------------
# API: Question generation
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST'])
def api_generate(request):
    """
    POST /api/generate/
    Body (JSON): { standard, subject, mode, num_questions,
                    student_name, student_email }
    Returns a full question payload.

    PHASE 3: student_name and student_email are required when
    mode='descriptive' — without them, there's no way to deliver a
    verified result later (email today, WhatsApp once configured).
    Not required for MCQ, since those are scored and shown instantly.
    """
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _json_error('Invalid JSON body.')

    standard      = str(body.get('standard', '')).strip()
    subject       = str(body.get('subject', '')).strip()
    mode          = str(body.get('mode', 'mcq')).strip().lower()
    num_questions = int(body.get('num_questions', 10))
    student_name  = str(body.get('student_name', '')).strip()
    student_email = str(body.get('student_email', '')).strip()

    if standard not in ('10', '11', '12'):
        return _json_error('Invalid standard.')
    if not subject:
        return _json_error('Subject is required.')
    if mode not in ('mcq', 'descriptive'):
        return _json_error('Mode must be "mcq" or "descriptive".')

    if mode == 'descriptive':
        if not student_name:
            return _json_error('Your name is required for descriptive tests.')
        if not student_email or '@' not in student_email:
            return _json_error('A valid email is required for descriptive tests.')

    # Restore session repeater state so questions don't repeat across API calls
    session_data = request.session.get('repeater_state')

    try:
        payload = run_engine(
            standard      = standard,
            subject       = subject,
            mode          = mode,
            num_questions = num_questions,
            session_data  = session_data,
        )
    except Exception as exc:
        logger.exception("Engine error: %s", exc)
        return _json_error('Question generation failed. Please try again.', status=500)

    # Persist session + save TestSession model
    test_session = TestSession.objects.create(
        standard       = standard,
        subject        = subject,
        mode           = mode,
        questions_json = payload,
        student_name   = student_name,
        student_email  = student_email,
    )
    payload['session_id'] = str(test_session.session_id)

    # Save repeater state so re-calls don't repeat questions
    request.session['repeater_state']   = payload.get('_repeater_state', {})
    request.session['active_session_pk'] = test_session.pk

    return _json_ok({'payload': payload})


# ---------------------------------------------------------------------------
# API: MCQ submission and scoring
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST'])
def api_submit_mcq(request):
    """
    POST /api/submit/mcq/
    Body (JSON): { session_id, answers: { "1": 2, "2": 0, ... } }
    Returns score breakdown.
    """
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _json_error('Invalid JSON body.')

    session_id = body.get('session_id', '')
    answers    = body.get('answers', {})  # {question_id_str: selected_index}

    try:
        test_session = TestSession.objects.get(session_id=session_id, mode='mcq')
    except TestSession.DoesNotExist:
        return _json_error('Session not found.', status=404)

    if test_session.completed:
        return _json_error('This test has already been submitted.', status=409)

    questions  = test_session.questions_json.get('questions', [])
    total_q    = len(questions)
    correct_q  = 0
    wrong_q    = 0
    skipped_q  = 0
    question_results = []

    for q in questions:
        qid           = str(q['id'])
        correct_idx   = q.get('answer_index', -1)
        submitted_idx = answers.get(qid)

        if submitted_idx is None:
            skipped_q += 1
            status     = 'skipped'
        elif int(submitted_idx) == correct_idx:
            correct_q += 1
            status     = 'correct'
        else:
            wrong_q += 1
            status   = 'wrong'

        question_results.append({
            'id':           q['id'],
            'text':         q['text'],
            'topic':        q.get('topic', ''),
            'status':       status,
            'your_answer':  q['options'][int(submitted_idx)] if submitted_idx is not None else None,
            'correct_answer': q['options'][correct_idx] if correct_idx >= 0 else None,
        })

    score = round((correct_q / max(total_q, 1)) * 100, 2)

    # Persist result
    MCQSubmission.objects.create(
        session    = test_session,
        answers_json = answers,
        score      = score,
        total_q    = total_q,
        correct_q  = correct_q,
        wrong_q    = wrong_q,
        skipped_q  = skipped_q,
    )
    test_session.completed = True
    test_session.save()

    # Clear repeater state for a fresh start next time
    request.session.pop('repeater_state', None)

    return _json_ok({
        'score':           score,
        'total':           total_q,
        'correct':         correct_q,
        'wrong':           wrong_q,
        'skipped':         skipped_q,
        'question_results': question_results,
        'grade':           _letter_grade(score),
    })


def _letter_grade(score: float) -> str:
    if score >= 90:  return 'A+'
    if score >= 80:  return 'A'
    if score >= 70:  return 'B'
    if score >= 60:  return 'C'
    if score >= 50:  return 'D'
    return 'F'


# ---------------------------------------------------------------------------
# API: Descriptive submission
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST'])
def api_submit_descriptive(request):
    """
    POST /api/submit/descriptive/  (multipart/form-data)
    Fields: session_id, text_notes, pdf_file (REQUIRED)

    PHASE 3: A PDF answer sheet is mandatory. Frontend validation
    catches most cases, but server-side validation is the real
    guarantee — anyone could call this endpoint directly (e.g. via
    curl or Postman) and bypass any JavaScript-only check. The
    OCR/evaluation pipeline downstream assumes a real PDF exists,
    so we reject incomplete submissions here rather than silently
    accepting an empty one.

    The PDF is automatically evaluated using the local keyword-matching
    engine (no AI API). If it cannot be read (e.g. it's a scanned image
    with no text layer), the submission falls back to 'pending' status
    for manual teacher review — automated evaluation never silently
    fails or guesses.
    """
    session_id = request.POST.get('session_id', '')
    text_notes = request.POST.get('text_notes', '')
    pdf_file   = request.FILES.get('pdf_file')

    # ── Phase 3 fix: PDF is mandatory, validated server-side ──
    if not pdf_file:
        return _json_error(
            'A PDF answer sheet is required for submission. '
            'Please upload your answer sheet before submitting.',
            status=400
        )

    # File type check — don't trust the filename extension alone,
    # but it's a reasonable first filter combined with content_type.
    is_pdf_extension = pdf_file.name.lower().endswith('.pdf')
    is_pdf_mimetype  = pdf_file.content_type in (
        'application/pdf', 'application/x-pdf'
    )
    if not (is_pdf_extension and is_pdf_mimetype):
        return _json_error(
            'Only PDF files are accepted for answer sheet submission.',
            status=400
        )

    # Size check — matches the 10 MB limit already enforced client-side
    # in app.js, now also enforced here so it can't be bypassed.
    max_size_bytes = 10 * 1024 * 1024  # 10 MB
    if pdf_file.size > max_size_bytes:
        return _json_error(
            'PDF file is too large. Maximum allowed size is 10 MB.',
            status=400
        )

    try:
        test_session = TestSession.objects.get(
            session_id = session_id,
            mode       = 'descriptive'
        )
    except TestSession.DoesNotExist:
        return _json_error('Session not found.', status=404)

    if test_session.completed:
        return _json_error('This test has already been submitted.', status=409)

    submission = DescriptiveSubmission.objects.create(
        session    = test_session,
        text_notes = text_notes,
        pdf_file   = pdf_file,
    )
    test_session.completed = True
    test_session.save()

    # ── PHASE B/3: Automated keyword evaluation + two-tier review ───────
    # pdf_file is now guaranteed present (validated above), so the
    # evaluation pipeline always runs for descriptive submissions.
    evaluation_summary = None
    try:
        questions   = test_session.questions_json.get('questions', [])
        eval_result = evaluate_pdf_submission(questions, submission.pdf_file.path)

        submission.evaluation_json = eval_result.to_dict()

        if eval_result.success:
            submission.evaluated_at = timezone.now()

            if eval_result.needs_review:
                # Low score and/or unreliable OCR — route to teacher
                # for verification before sending result to student.
                submission.status             = 'flagged_for_review'
                submission.evaluator_feedback = (
                    f"{eval_result.overall_feedback} "
                    f"⚠ Flagged for review: {eval_result.review_reason}"
                )
                # No email yet — teacher must verify first

            else:
                # Clean auto-evaluation — confident result, no flags.
                # Send email directly without needing teacher action.
                submission.status             = 'evaluated'
                submission.evaluator_feedback = eval_result.overall_feedback

                # Auto-generate a token so the email has a reference ID
                submission.generate_verification_token()
                submission.save()

                # Send email immediately
                from .core_engine.notifications import send_result_to_student
                sent = send_result_to_student(submission)
                if sent:
                    submission.notified_at = timezone.now()
                    logger.info(
                        "Auto-evaluation email sent to %s for session %s",
                        test_session.student_email, session_id,
                    )
                else:
                    logger.warning(
                        "Auto-evaluation email FAILED for session %s — "
                        "check EMAIL_HOST_USER and EMAIL_HOST_PASSWORD "
                        "in settings.py", session_id,
                    )

            evaluation_summary = {
                'score':        eval_result.total_score,
                'total':        eval_result.total_marks,
                'percentage':   eval_result.percentage,
                'grade':        eval_result.grade,
                'needs_review': eval_result.needs_review,
            }

        else:
            # PDF could not be read at all — log WHY so we can debug it.
            # Most common cause: Tesseract/Poppler not installed on Windows.
            submission.status             = 'pending'
            submission.evaluator_feedback = eval_result.overall_feedback
            logger.warning(
                "PDF evaluation FAILED for session %s — "
                "extraction error: %s | "
                "is_scanned: %s | "
                "This usually means Tesseract OCR or Poppler is not "
                "installed on this machine. See ocr_extractor.py for "
                "download links and settings.py for path configuration.",
                session_id,
                eval_result.error_message,
                eval_result.is_scanned,
            )

        submission.save()

    except Exception as exc:
        logger.exception(
            "PDF evaluation raised an exception for session %s: %s",
            session_id, exc,
        )
        submission.status             = 'pending'
        submission.evaluator_feedback = (
            'Automated evaluation could not be completed; this '
            'submission has been routed for manual review.'
        )
        submission.save()

    request.session.pop('repeater_state', None)

    response_data = {
        'message':       'Submission received. Your paper is under review.',
        'submission_id': str(test_session.session_id),
        'submitted_at':  submission.submitted_at.strftime('%d %b %Y, %I:%M %p'),
        'status':        submission.status,
    }
    if evaluation_summary:
        response_data['evaluation'] = evaluation_summary

    return _json_ok(response_data)


# ---------------------------------------------------------------------------
# API: PDF Receipt generation
# ---------------------------------------------------------------------------

@require_http_methods(['GET'])
def api_receipt(request, session_id: str):
    """
    GET /api/receipt/<session_id>/
    Generates and returns a PDF acknowledgement receipt.
    """
    try:
        test_session = TestSession.objects.get(session_id=session_id)
    except TestSession.DoesNotExist:
        raise Http404('Session not found.')

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib          import colors
        from reportlab.lib.units    import cm
        from reportlab.platypus     import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles   import getSampleStyleSheet, ParagraphStyle
        from io                     import BytesIO

        buffer = BytesIO()
        doc    = SimpleDocTemplate(buffer, pagesize=A4,
                                   topMargin=2*cm, bottomMargin=2*cm,
                                   leftMargin=2*cm, rightMargin=2*cm)

        styles  = getSampleStyleSheet()
        heading = ParagraphStyle('Heading', parent=styles['Heading1'],
                                 textColor=colors.HexColor('#1B3A6B'), fontSize=20)
        subhead = ParagraphStyle('Sub', parent=styles['Normal'],
                                 textColor=colors.HexColor('#14B8A6'), fontSize=12)
        body    = styles['Normal']

        elements = [
            Paragraph("Online Test Platform", heading),
            Paragraph("Submission Receipt", subhead),
            Spacer(1, 0.5*cm),
        ]

        data = [
            ['Session ID',  str(test_session.session_id)],
            ['Standard',    f"Class {test_session.standard}"],
            ['Subject',     test_session.subject.replace('_', ' ').title()],
            ['Mode',        test_session.mode.upper()],
            ['Submitted',   test_session.created_at.strftime('%d %b %Y, %I:%M %p')],
            ['Status',      'Under Review — Evaluation Pending'],
        ]

        table = Table(data, colWidths=[5*cm, 11*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#EFF6FF')),
            ('TEXTCOLOR',  (0, 0), (0, -1), colors.HexColor('#1B3A6B')),
            ('FONTNAME',   (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME',   (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE',   (0, 0), (-1, -1), 11),
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, colors.HexColor('#F0F9FF')]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ]))

        elements.append(table)
        elements.append(Spacer(1, 1*cm))
        elements.append(Paragraph(
            "Keep this receipt for your records. "
            "Your answers will be evaluated and results will be communicated "
            "through your institution.",
            body
        ))

        doc.build(elements)
        pdf_bytes = buffer.getvalue()
        buffer.close()

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = (
            f'attachment; filename="receipt_{session_id[:8]}.pdf"'
        )
        return response

    except ImportError:
        return _json_error(
            'PDF generation requires reportlab. Run: pip install reportlab',
            status=501
        )