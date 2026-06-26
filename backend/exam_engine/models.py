"""
models.py  —  exam_engine
──────────────────────────
Minimal Phase 1 models for persisting exam sessions and submissions.
Phase 2 can extend these with student user accounts, detailed analytics,
and per-question response history.
"""

from django.db import models
import uuid


class ExamSession(models.Model):
    """Records a single student exam attempt."""

    class Mode(models.TextChoices):
        MCQ         = 'mcq',         'Multiple Choice'
        DESCRIPTIVE = 'descriptive', 'Descriptive'

    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress', 'In Progress'
        SUBMITTED   = 'submitted',   'Submitted'
        EVALUATED   = 'evaluated',   'Evaluated'

    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    standard      = models.CharField(max_length=10)
    subject       = models.CharField(max_length=50)
    mode          = models.CharField(max_length=15, choices=Mode.choices)
    status        = models.CharField(max_length=15, choices=Status.choices,
                                     default=Status.IN_PROGRESS)
    score         = models.FloatField(null=True, blank=True)
    max_score     = models.FloatField(null=True, blank=True)
    student_name  = models.CharField(max_length=100, blank=True, default='')
    created_at    = models.DateTimeField(auto_now_add=True)
    submitted_at  = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Exam Session'
        verbose_name_plural = 'Exam Sessions'

    def __str__(self):
        return f"{self.standard} {self.subject} [{self.mode}] – {self.status}"

    @property
    def percentage(self):
        if self.score is not None and self.max_score:
            return round(self.score / self.max_score * 100, 1)
        return None


class PDFSubmission(models.Model):
    """Stores metadata for a descriptive test PDF upload."""
    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session       = models.ForeignKey(ExamSession, on_delete=models.CASCADE,
                                      related_name='pdf_submissions')
    file_path     = models.CharField(max_length=500)
    uploaded_at   = models.DateTimeField(auto_now_add=True)
    is_evaluated  = models.BooleanField(default=False)

    def __str__(self):
        return f"PDF for session {self.session_id}"
