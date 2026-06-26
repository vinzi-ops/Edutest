"""
URL routes for the exam_engine Django app.
All mounted under /api/exam/ in the project urls.py.
"""

from django.urls import path
from exam_engine import views

app_name = 'exam_engine'

urlpatterns = [
    # Catalogue of available standards and subjects
    path('catalogue/',            views.catalogue,             name='catalogue'),
    # Generate a question set
    path('generate/',             views.generate_questions,    name='generate'),
    # Submit answers
    path('submit/mcq/',           views.submit_mcq,            name='submit_mcq'),
    path('submit/descriptive/',   views.submit_descriptive,    name='submit_descriptive'),
    # PDF upload for descriptive mode
    path('upload/pdf/',           views.upload_pdf,            name='upload_pdf'),
]
