"""
exam_app/management/commands/test_email.py

Quick email delivery test — run this to confirm your Gmail
credentials in settings.py are working correctly BEFORE
students start submitting descriptive papers.

Usage:
    python manage.py test_email your.address@gmail.com

Sends a test email to the address you specify. If it arrives,
email delivery is fully configured. If it fails, the error
message will tell you exactly what's wrong.
"""

from django.core.management.base import BaseCommand, CommandError
from django.core.mail import send_mail
from django.conf import settings


class Command(BaseCommand):
    help = 'Sends a test email to verify your email configuration is working.'

    def add_arguments(self, parser):
        parser.add_argument(
            'recipient',
            type=str,
            help='Email address to send the test message to.',
        )

    def handle(self, *args, **options):
        recipient = options['recipient']

        self.stdout.write(f'Sending test email to {recipient}...')
        self.stdout.write(
            f'Using: {settings.EMAIL_BACKEND}'
        )

        try:
            send_mail(
                subject='EduTest — Email Configuration Test',
                message=(
                    'This is a test email from your EduTest platform.\n\n'
                    'If you received this, your email configuration is '
                    'working correctly and students will receive their '
                    'results after teacher verification.\n\n'
                    '— EduTest Online Test Platform'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
            )
            self.stdout.write(self.style.SUCCESS(
                f'SUCCESS — test email sent to {recipient}. '
                f'Check your inbox (and spam folder).'
            ))
        except Exception as exc:
            raise CommandError(
                f'FAILED to send email: {exc}\n\n'
                f'Most common causes:\n'
                f'  1. EMAIL_HOST_USER is still the placeholder '
                f'(your.gmail@gmail.com)\n'
                f'  2. EMAIL_HOST_PASSWORD is wrong or expired '
                f'(use an App Password, not your normal Gmail password)\n'
                f'  3. 2-Factor Authentication is not enabled on your '
                f'Google account (required for App Passwords)\n'
                f'  4. Less secure app access blocked — use App Password '
                f'method instead\n\n'
                f'Setup guide:\n'
                f'  myaccount.google.com → Security → App Passwords'
            )
