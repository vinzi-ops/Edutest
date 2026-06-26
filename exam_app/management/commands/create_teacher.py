"""
exam_app/management/commands/create_teacher.py

PHASE 3 — Quick helper to create a teacher login.
Creates both the Django User account and the linked Teacher profile
in one step, since they're always needed together for dashboard
access — there's no point creating a User without a Teacher profile,
since the dashboard login explicitly checks for one.

Usage:
    python manage.py create_teacher
    (interactive prompts for username, name, subject, email, password)
"""

import getpass

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from exam_app.models import Teacher


class Command(BaseCommand):
    help = 'Creates a teacher login (User + linked Teacher profile) interactively.'

    def handle(self, *args, **options):
        username = input('Username: ').strip()
        if not username:
            self.stdout.write(self.style.ERROR('Username cannot be empty.'))
            return
        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.ERROR(f'A user named "{username}" already exists.')
            )
            return

        name = input('Full name: ').strip()
        subject = input('Subject specialisation (optional): ').strip()
        email = input('Email (optional): ').strip()

        password = getpass.getpass('Password: ')
        password_confirm = getpass.getpass('Confirm password: ')

        if not password:
            self.stdout.write(self.style.ERROR('Password cannot be empty.'))
            return
        if password != password_confirm:
            self.stdout.write(self.style.ERROR('Passwords did not match.'))
            return

        user = User.objects.create_user(
            username=username, password=password, email=email,
        )
        Teacher.objects.create(
            user=user, name=name, subject_specialisation=subject,
        )

        self.stdout.write(self.style.SUCCESS(
            f'Teacher account created: "{username}" ({name or "no name set"}). '
            f'They can now log in at /dashboard/login/'
        ))
