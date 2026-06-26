"""
exam_app/models.py

Database models for the Online Test Platform.
Tracks student sessions, generated tests, and submissions.
"""

from django.db import models
from django.contrib.auth.models import User
import uuid
import secrets


class Teacher(models.Model):
    """
    A teacher account, linked to Django's built-in User model for
    authentication (login/password handled entirely by Django's
    proven auth system — we don't reinvent that here).

    Design note — built for future multi-institution growth:
    when that's needed, the only change required is adding an
    Institution model and a `institution = ForeignKey(Institution)`
    field here and on TestSession. No existing logic needs to be
    rewritten — same extension-point pattern used throughout this
    project (e.g. descriptive_evaluator.py's abstract interface).
    """
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='teacher_profile'
    )
    name = models.CharField(max_length=150)
    subject_specialisation = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Teacher'


class TestSession(models.Model):
    """
    Represents one complete test taken by a student.
    Stores the generated question payload so results can be reconciled.
    """

    MODE_CHOICES = [
        ('mcq', 'Multiple Choice'),
        ('descriptive', 'Descriptive / Written'),
    ]

    session_id   = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    standard     = models.CharField(max_length=5)           # '10', '11', '12'
    subject      = models.CharField(max_length=100)
    mode         = models.CharField(max_length=20, choices=MODE_CHOICES)
    questions_json = models.JSONField()                      # Full payload from engine

    # Phase 3 — minimal student identity, collected once before a
    # descriptive test starts. Needed so a verified result can
    # actually be delivered somewhere (email today, WhatsApp later).
    # Left blank for MCQ tests, which don't need delivery.
    student_name  = models.CharField(max_length=150, blank=True)
    student_email = models.EmailField(blank=True)

    created_at   = models.DateTimeField(auto_now_add=True)
    completed    = models.BooleanField(default=False)

    def __str__(self):
        return f"[{self.standard}] {self.subject} ({self.mode}) — {self.session_id}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Test Session'


class MCQSubmission(models.Model):
    """Stores a student's submitted MCQ answers and computed score."""

    session      = models.OneToOneField(TestSession, on_delete=models.CASCADE,
                                        related_name='mcq_submission')
    answers_json = models.JSONField()    # {question_id: selected_option_index}
    score        = models.FloatField()   # percentage 0–100
    total_q      = models.IntegerField()
    correct_q    = models.IntegerField()
    wrong_q      = models.IntegerField()
    skipped_q    = models.IntegerField()
    submitted_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"MCQ result — {self.session.session_id} — {self.score:.1f}%"


class DescriptiveSubmission(models.Model):
    """
    Stores a student's descriptive submission (PDF file path).
    Evaluation status links to Phase 2/3 evaluator.
    """

    STATUS_CHOICES = [
        ('pending',            'Pending Review'),           # extraction failed entirely
        ('evaluated',          'Evaluated'),                 # auto-scored, no concerns
        ('flagged_for_review', 'Flagged for Teacher Review'), # auto-scored but low confidence
        ('verified',           'Verified by Teacher'),        # teacher confirmed/overrode
        ('rejected',           'Rejected — Resubmit'),
    ]

    session       = models.OneToOneField(TestSession, on_delete=models.CASCADE,
                                         related_name='desc_submission')
    pdf_file      = models.FileField(upload_to='submissions/%Y/%m/%d/')
    text_notes    = models.TextField(blank=True)             # Optional quick-notes from textarea
    status        = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    evaluator_feedback = models.TextField(blank=True)        # Populated by Phase 2
    evaluation_json = models.JSONField(null=True, blank=True) # Per-question keyword-match breakdown
    evaluated_at  = models.DateTimeField(null=True, blank=True)
    submitted_at  = models.DateTimeField(auto_now_add=True)

    # ── Phase 3: teacher review fields ──────────────────────────────
    reviewed_by      = models.ForeignKey(
        Teacher, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_submissions',
    )
    teacher_comment   = models.TextField(blank=True)
    final_score       = models.FloatField(null=True, blank=True)  # set when teacher verifies
    verified_at        = models.DateTimeField(null=True, blank=True)

    # ── Phase 3: result delivery ─────────────────────────────────────
    verification_token = models.CharField(
        max_length=64, blank=True, unique=True, null=True,
        help_text='Generated when a result is verified and ready to deliver.'
    )
    notified_at         = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Desc result — {self.session.session_id} — {self.status}"

    def generate_verification_token(self) -> str:
        """
        Generate a cryptographically secure token for this submission's
        result delivery (e.g. a results-lookup link sent by email).
        Uses Python's `secrets` module — designed specifically for
        security-sensitive random values, unlike the `random` module.
        """
        token = secrets.token_urlsafe(32)
        self.verification_token = token
        return token
