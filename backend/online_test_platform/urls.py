"""
URL Configuration for online_test_platform project.
All exam engine API endpoints are namespaced under /api/exam/
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView

urlpatterns = [
    path('admin/', admin.site.urls),
    # Serve the SPA frontend at root
    path('', TemplateView.as_view(template_name='index.html'), name='home'),
    # All exam engine API routes
    path('api/exam/', include('exam_engine.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
