"""
teacher_dashboard/urls.py
"""

from django.urls import path
from . import views

app_name = 'teacher_dashboard'

urlpatterns = [
    path('login/', views.teacher_login, name='login'),
    path('logout/', views.teacher_logout, name='logout'),
    path('', views.review_queue, name='queue'),
    path('submission/<int:submission_id>/', views.submission_detail, name='detail'),
]
