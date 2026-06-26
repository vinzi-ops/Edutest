"""
exam_app/core_engine/notifications.py

PHASE 3 — Result Delivery / Notification Module.

Defines a swappable interface for delivering verified results to
students — the exact same abstract-interface pattern used by
descriptive_evaluator.py for evaluation backends in Phase B.

TODAY:   EmailNotifier is the working implementation. It's free, uses
         Django's built-in email framework, and needs no external
         business account or approval process.

FUTURE:  WhatsAppNotifier is a clean stub. Implement it once you've
         set up a Meta Business WhatsApp account (see project
         discussion — requires Meta Business/Developer account, a
         dedicated business phone number, and app review for
         production use). The dashboard's verification view never
         needs to change to support the swap — only NOTIFIER_CLASS
         below changes.
"""

import logging
from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


class BaseNotifier(ABC):
    """Abstract interface every result-delivery channel must implement."""

    @abstractmethod
    def send_result(self, submission) -> bool:
        """
        Deliver a verified result to the student.

        Args:
            submission: a DescriptiveSubmission instance, already
                        verified (status='verified'), with
                        final_score and verification_token set.

        Returns:
            True if delivery succeeded, False otherwise. Should never
            raise — failures are logged and reported via the return
            value so the caller can decide what to do next (e.g.
            show a warning, flag for manual follow-up).
        """
        ...

    def is_available(self) -> bool:
        """Whether this notifier's configuration is ready to use."""
        return True

    @property
    def name(self) -> str:
        return self.__class__.__name__


class EmailNotifier(BaseNotifier):
    """
    PHASE 3 — working implementation.
    Sends the verified result via Django's built-in email framework.

    No external account or business verification needed. For local
    development, EMAIL_BACKEND defaults to Django's console backend,
    which just prints the email to your terminal instead of actually
    sending it — perfect for testing without real SMTP credentials.
    """

    def is_available(self) -> bool:
        return bool(getattr(settings, 'DEFAULT_FROM_EMAIL', None))

    def send_result(self, submission) -> bool:
        session = submission.session

        if not session.student_email:
            logger.warning(
                "Cannot email result for session %s — no student_email saved.",
                session.session_id,
            )
            return False

        total_marks = (
            submission.evaluation_json.get('total_marks', '—')
            if submission.evaluation_json else '—'
        )

        subject_line = f"Your {session.subject} test result is ready"
        body = (
            f"Hi {session.student_name or 'Student'},\n\n"
            f"Your descriptive test for {session.subject} "
            f"(Class {session.standard}) has been reviewed and verified.\n\n"
            f"Final Score: {submission.final_score} / {total_marks}\n\n"
            f"Feedback:\n{submission.evaluator_feedback}\n\n"
            f"Reference ID: {submission.verification_token}\n\n"
            f"— EduTest Online Test Platform"
        )

        try:
            send_mail(
                subject_line,
                body,
                getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@edutest.local'),
                [session.student_email],
                fail_silently=False,
            )
            return True
        except Exception as exc:
            logger.exception(
                "Failed to email result for session %s: %s",
                session.session_id, exc,
            )
            return False


class WhatsAppNotifier(BaseNotifier):
    """
    PHASE 3 SKELETON — implement once your Meta Business WhatsApp
    account is configured. See the project's earlier discussion for
    setup requirements:
        - Meta Business/Developer account
        - A dedicated phone number registered for business API use
          (cannot be your personal WhatsApp number)
        - App review/business verification from Meta for production
          use (a sandbox exists for a few test numbers without review)
        - Per-message cost beyond a small free monthly allowance

    is_available() returning False means this notifier is simply
    skipped — wiring this in later carries zero risk to students
    currently relying on EmailNotifier.
    """

    def __init__(self, api_token: str = None, phone_number_id: str = None):
        self._api_token = api_token
        self._phone_number_id = phone_number_id

    def is_available(self) -> bool:
        return bool(self._api_token and self._phone_number_id)

    def send_result(self, submission) -> bool:
        """
        TODO (future): implement using the Meta WhatsApp Business
        Cloud API. Suggested approach:
            1. pip install requests
            2. POST to:
               https://graph.facebook.com/v19.0/{phone_number_id}/messages
               using a pre-approved message template containing the
               score and a results link.
            3. Requires the student's phone number — would need an
               additional `student_phone` field on TestSession,
               collected the same way student_email is today.
        """
        raise NotImplementedError(
            "WhatsAppNotifier.send_result() is a Phase 3 placeholder. "
            "Implement with the Meta WhatsApp Business Cloud API once "
            "your business account is approved."
        )


# ---------------------------------------------------------------------------
# Active notifier — swap this single line to change the delivery channel.
# Same swappable-interface pattern as EVALUATOR_CLASS in engine.py.
# ---------------------------------------------------------------------------
NOTIFIER_CLASS = EmailNotifier


def send_result_to_student(submission) -> bool:
    """
    Convenience wrapper used by the dashboard's verification view.
    Tries the configured notifier; if it's not available/configured,
    fails gracefully (returns False) rather than crashing the
    verification flow — a teacher can still see the result was
    verified even if delivery couldn't be confirmed.
    """
    notifier = NOTIFIER_CLASS()
    if not notifier.is_available():
        logger.warning(
            "%s is not available/configured — result not sent for "
            "session %s.",
            NOTIFIER_CLASS.__name__, submission.session.session_id,
        )
        return False
    return notifier.send_result(submission)
