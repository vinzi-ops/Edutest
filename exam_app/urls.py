"""
exam_app/urls.py
URL routing for the exam application.
"""

from django.urls import path
from . import views

app_name = 'exam_app'

urlpatterns = [
    # -----------------------------------------------------------------------
    # Frontend SPA entry point
    # -----------------------------------------------------------------------
    path('', views.index, name='index'),

    # -----------------------------------------------------------------------
    # API endpoints (consumed by app.js via fetch)
    # -----------------------------------------------------------------------

    # Returns available subjects for a given standard
    path('api/subjects/<str:standard>/', views.api_subjects, name='api_subjects'),

    # Generates and returns a full question set payload
    path('api/generate/', views.api_generate, name='api_generate'),

    # Receives and scores MCQ answers
    path('api/submit/mcq/', views.api_submit_mcq, name='api_submit_mcq'),

    # Receives descriptive PDF + notes
    path('api/submit/descriptive/', views.api_submit_descriptive, name='api_submit_descriptive'),

    # Returns a PDF receipt for descriptive submissions
    path('api/receipt/<str:session_id>/', views.api_receipt, name='api_receipt'),
]
