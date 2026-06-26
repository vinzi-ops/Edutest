"""exam_app/apps.py"""
from django.apps import AppConfig


class ExamAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'exam_app'
    verbose_name = 'Online Test Platform'
