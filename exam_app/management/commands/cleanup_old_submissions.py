"""
exam_app/management/commands/cleanup_old_submissions.py

PHASE 3 — Data Retention Module.

Run this command to clean up old test data:

    python manage.py cleanup_old_submissions

Add --dry-run to preview exactly what would be deleted without
actually deleting anything:

    python manage.py cleanup_old_submissions --dry-run

═══════════════════════════════════════════════════════════════
TWO-PASS DESIGN
═══════════════════════════════════════════════════════════════

PASS 1 — Early PDF-only cleanup (fast tier)
  Descriptive submissions that were successfully auto-evaluated
  (status = 'evaluated' or 'verified') have their PDF FILE deleted
  after EVALUATED_PDF_RETENTION_DAYS (default: 1 day). The database
  row — including the score, feedback, and found/missing keywords —
  is left completely untouched. The score has already been shown to
  the student and saved; the heavy PDF binary is the only thing that
  gets removed early.

PASS 2 — Full session cleanup (backstop tier)
  ANY test session — regardless of mode, status, or whether it was
  ever submitted — is fully deleted (database row + any remaining
  PDF file) after DATA_RETENTION_DAYS (default: 30 days). This is
  the original Option A rule, acting as a guaranteed final cleanup
  for everything: completed MCQ tests, completed descriptive tests
  of any status, and abandoned/incomplete sessions that were never
  submitted at all.

Why a PDF file deleted in Pass 1 doesn't break Pass 2:
  Django's FileField simply has no file to delete the second time
  around — deleting an already-missing file is treated as a no-op,
  not an error, in this command's design.
"""

import os
import logging
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from exam_app.models import TestSession, DescriptiveSubmission

logger = logging.getLogger(__name__)

# Statuses considered "settled" — no further human review is expected,
# so their PDF file is safe to remove early.
_SETTLED_STATUSES = ('evaluated', 'verified')


class Command(BaseCommand):
    help = (
        "Cleans up old test data in two tiers: (1) deletes PDF files "
        "for successfully evaluated submissions after a short grace "
        "period, and (2) fully deletes any test session older than "
        "the full retention window, as a final backstop."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Preview what would be deleted without deleting anything.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        now     = timezone.now()

        pdf_cutoff = now - timedelta(
            days=getattr(settings, 'EVALUATED_PDF_RETENTION_DAYS', 1)
        )
        full_cutoff = now - timedelta(
            days=getattr(settings, 'DATA_RETENTION_DAYS', 30)
        )

        if dry_run:
            self.stdout.write(self.style.WARNING(
                '--- DRY RUN — nothing will actually be deleted ---'
            ))

        self._run_pdf_only_cleanup(pdf_cutoff, dry_run)
        self._run_full_session_cleanup(full_cutoff, dry_run)

    # ------------------------------------------------------------------
    # PASS 1 — Early PDF-only cleanup for settled submissions
    # ------------------------------------------------------------------

    def _run_pdf_only_cleanup(self, cutoff, dry_run):
        candidates = DescriptiveSubmission.objects.filter(
            status__in=_SETTLED_STATUSES,
            submitted_at__lt=cutoff,
        ).exclude(pdf_file='')

        count = 0
        for submission in candidates:
            if not submission.pdf_file:
                continue  # already cleaned up, or never had a file

            file_path = submission.pdf_file.path
            file_exists = os.path.exists(file_path)

            self.stdout.write(
                f"  [PDF-only] Session {submission.session.session_id} "
                f"| status={submission.status} "
                f"| submitted={submission.submitted_at:%Y-%m-%d} "
                f"| file_exists={file_exists}"
            )

            if not dry_run and file_exists:
                try:
                    os.remove(file_path)
                except OSError as exc:
                    logger.warning(
                        "Could not delete PDF %s: %s", file_path, exc
                    )
                    continue

            if not dry_run:
                # Clear the FileField reference so Django (and the
                # admin/dashboard) correctly shows "file no longer
                # available" instead of a broken link.
                submission.pdf_file.name = ''
                submission.save(update_fields=['pdf_file'])

            count += 1

        verb = 'Would remove' if dry_run else 'Removed'
        self.stdout.write(self.style.SUCCESS(
            f"[Pass 1] {verb} {count} PDF file(s) from settled submissions."
        ))

    # ------------------------------------------------------------------
    # PASS 2 — Full session cleanup backstop
    # ------------------------------------------------------------------

    def _run_full_session_cleanup(self, cutoff, dry_run):
        old_sessions = []

        for session in TestSession.objects.all():
            reference_date = self._get_reference_date(session)
            if reference_date < cutoff:
                old_sessions.append(session)

        for session in old_sessions:
            self._delete_pdf_if_present(session, dry_run)
            self.stdout.write(
                f"  [Full delete] Session {session.session_id} "
                f"| {session.standard} {session.subject} ({session.mode}) "
                f"| reference_date={self._get_reference_date(session):%Y-%m-%d}"
            )

        if not dry_run:
            session_ids = [s.id for s in old_sessions]
            # CASCADE on MCQSubmission/DescriptiveSubmission's
            # ForeignKey/OneToOneField means deleting the TestSession
            # automatically deletes its related submission row too.
            TestSession.objects.filter(id__in=session_ids).delete()

        verb = 'Would delete' if dry_run else 'Deleted'
        self.stdout.write(self.style.SUCCESS(
            f"[Pass 2] {verb} {len(old_sessions)} test session(s) "
            f"(and their submissions) older than the retention window."
        ))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_reference_date(self, session: TestSession):
        """
        Determine the date to measure retention from for a given session:
          - If it has an MCQ submission, use when it was submitted.
          - If it has a descriptive submission, use when it was submitted.
          - Otherwise (abandoned/incomplete test), use when it was created.
        """
        # Django gives OneToOneField reverse accessors that raise
        # RelatedObjectDoesNotExist (a subclass of AttributeError) if
        # no related row exists — hasattr() safely catches that.
        if hasattr(session, 'mcq_submission'):
            return session.mcq_submission.submitted_at
        if hasattr(session, 'desc_submission'):
            return session.desc_submission.submitted_at
        return session.created_at

    def _delete_pdf_if_present(self, session: TestSession, dry_run: bool):
        """Delete the PDF file on disk for a descriptive session, if any."""
        if not hasattr(session, 'desc_submission'):
            return
        submission = session.desc_submission
        if not submission.pdf_file:
            return

        file_path = submission.pdf_file.path
        if dry_run:
            return  # don't touch disk in dry-run mode

        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError as exc:
                logger.warning("Could not delete PDF %s: %s", file_path, exc)
