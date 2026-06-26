"""
teacher_dashboard/views.py

Teacher-facing views: login, review queue, submission detail/override.

This app is deliberately a thin layer over exam_app's models — all
domain logic (evaluation, scoring, OCR, keyword matching) lives in
exam_app.core_engine. This app is purely the human review UI on top
of it, kept separate so it stays cleanly swappable as discussed
(e.g. if this grows into a full multi-institution dashboard later).
"""

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils import timezone

from exam_app.models import DescriptiveSubmission
from exam_app.core_engine.notifications import send_result_to_student
from .forms import OverrideScoreForm


def teacher_login(request):
    """Simple username/password login, restricted to Teacher accounts."""
    if request.user.is_authenticated:
        return redirect('teacher_dashboard:queue')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)

        if user is not None and hasattr(user, 'teacher_profile'):
            login(request, user)
            return redirect('teacher_dashboard:queue')
        elif user is not None:
            error = 'This account is not registered as a teacher.'
        else:
            error = 'Invalid username or password.'

    return render(request, 'teacher_dashboard/login.html', {'error': error})


def teacher_logout(request):
    logout(request)
    return redirect('teacher_dashboard:login')


@login_required(login_url='teacher_dashboard:login')
def review_queue(request):
    """Lists all submissions awaiting teacher attention, oldest first."""
    submissions = (
        DescriptiveSubmission.objects
        .filter(status__in=['flagged_for_review', 'pending'])
        .select_related('session')
        .order_by('submitted_at')
    )
    return render(request, 'teacher_dashboard/queue.html', {
        'submissions': submissions,
    })


@login_required(login_url='teacher_dashboard:login')
def submission_detail(request, submission_id):
    """
    Shows the PDF, the engine's full evaluation breakdown, and a form
    for the teacher to confirm/override the score. On submit, marks
    the submission 'verified', generates a delivery token, and
    attempts to notify the student.
    """
    submission = get_object_or_404(DescriptiveSubmission, id=submission_id)
    session = submission.session

    if request.method == 'POST':
        form = OverrideScoreForm(request.POST)
        if form.is_valid():
            teacher = request.user.teacher_profile

            submission.final_score     = form.cleaned_data['final_score']
            submission.teacher_comment = form.cleaned_data['comment']
            submission.reviewed_by     = teacher
            submission.status          = 'verified'
            submission.verified_at     = timezone.now()
            submission.generate_verification_token()
            submission.save()

            sent = send_result_to_student(submission)
            if sent:
                submission.notified_at = timezone.now()
                submission.save(update_fields=['notified_at'])
                messages.success(
                    request,
                    f'Result verified and email sent to '
                    f'{submission.session.student_email}.'
                )
            else:
                messages.warning(
                    request,
                    f'Result verified, but the email could NOT be sent to '
                    f'{submission.session.student_email}. '
                    f'Check that your Gmail App Password is correctly set '
                    f'in settings.py (EMAIL_HOST_USER and EMAIL_HOST_PASSWORD). '
                    f'The student has not been notified yet.'
                )
            return redirect('teacher_dashboard:queue')
    else:
        # Pre-fill with the engine's auto-computed score as a sensible
        # starting point — the teacher can accept it as-is or change it.
        suggested_score = None
        if submission.evaluation_json:
            suggested_score = submission.evaluation_json.get('total_score')
        form = OverrideScoreForm(initial={'final_score': suggested_score})

    return render(request, 'teacher_dashboard/detail.html', {
        'submission':  submission,
        'session':     session,
        'form':        form,
        'evaluation':  submission.evaluation_json or {},
    })

