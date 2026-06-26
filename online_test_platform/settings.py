"""
online_test_platform/settings.py
Django configuration for the Online Test Platform.
"""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = 'django-insecure-replace-this-in-production-with-env-variable'

DEBUG = True

ALLOWED_HOSTS = ['*']

# ---------------------------------------------------------------------------
# Application definition
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'exam_app',
    'teacher_dashboard',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'online_test_platform.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'online_test_platform.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Knowledge Base — path to corpus text files
# ---------------------------------------------------------------------------
KNOWLEDGE_BASE_DIR = BASE_DIR / 'knowledge_base'

# ---------------------------------------------------------------------------
# Session configuration (for repeater module)
# ---------------------------------------------------------------------------
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = 3600  # 1 hour

# ---------------------------------------------------------------------------
# Email Configuration — Phase 3
# Used to deliver verified descriptive test results to students.
#
# HOW TO CONFIGURE GMAIL IN 3 STEPS:
#   Step 1: Enable 2-Factor Authentication on your Google account
#           → myaccount.google.com → Security → 2-Step Verification
#   Step 2: Create an App Password (NOT your normal Gmail password)
#           → myaccount.google.com → Security → App Passwords
#           → Select "Mail" + "Windows Computer" → Generate
#           → Copy the 16-character password shown
#   Step 3: Fill in EMAIL_HOST_USER and EMAIL_HOST_PASSWORD below
#
# TESTING WITHOUT REAL EMAIL (default — prints to terminal):
#   Leave EMAIL_BACKEND as console.EmailBackend.
#   Every email will be printed in the runserver terminal instead
#   of actually being sent — perfect for local testing.
#
# SWITCHING TO REAL SENDING:
#   Change EMAIL_BACKEND to smtp.EmailBackend (shown below)
#   and fill in your Gmail credentials.
# ---------------------------------------------------------------------------

# ── Development mode (prints emails to terminal) ──
# EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# ── Production mode (actually sends emails via Gmail) ──
EMAIL_BACKEND       = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST          = 'smtp.gmail.com'
EMAIL_PORT          = 587
EMAIL_USE_TLS       = True
EMAIL_HOST_USER     = 'edutest9000@gmail.com'      # ← your Gmail address
EMAIL_HOST_PASSWORD = 'fltayaqgbbtcyezg'           # ← App Password (no spaces)
DEFAULT_FROM_EMAIL  = 'EduTest <edutest9000@gmail.com>'

# Teacher Dashboard auth redirect
LOGIN_URL = 'teacher_dashboard:login'

# ---------------------------------------------------------------------------
# Two-Tier Evaluation Thresholds — Phase 3
# A descriptive submission is automatically flagged for teacher review
# if EITHER condition is true:
#   1. The auto-evaluated score is below DESCRIPTIVE_REVIEW_THRESHOLD_PERCENT
#   2. OCR was used AND its confidence is below OCR_CONFIDENCE_THRESHOLD
#      (a low score might just mean OCR misread good handwriting —
#       this catches that case even if the score happens to look fine)
# ---------------------------------------------------------------------------
DESCRIPTIVE_REVIEW_THRESHOLD_PERCENT = 35
OCR_CONFIDENCE_THRESHOLD             = 70

# ---------------------------------------------------------------------------
# OCR Configuration — Phase 3
# Required only for evaluating scanned/handwritten PDF submissions.
# Update these to your actual install paths after installing:
#   Tesseract OCR: https://github.com/UB-Mannheim/tesseract/wiki
#   Poppler:       https://github.com/oschwartz10612/poppler-windows/releases
# Leave as None to rely on system PATH instead (common on Linux/Mac).
# ---------------------------------------------------------------------------
TESSERACT_CMD_PATH  =   r'C:\Program Files\Tesseract-OCR\tesseract.exe'
POPPLER_PATH        =   r'E:\Release-26.02.0-0\poppler-26.02.0\Library\bin'  # e.g. r'C:\poppler\Library\bin'

# ---------------------------------------------------------------------------
# Data Retention — Phase 3
# Tiered retention by submission outcome:
#   - Successfully auto-evaluated PDFs are deleted fast (the score
#     itself is preserved separately in the database — only the raw
#     PDF binary is removed early).
#   - Submissions awaiting teacher review keep their PDF for much
#     longer, since the teacher must actually see the file.
#   - Every test session (regardless of outcome) is fully removed
#     from the database after DATA_RETENTION_DAYS, as a final backstop.
# Run manually with: python manage.py cleanup_old_submissions
# ---------------------------------------------------------------------------
EVALUATED_PDF_RETENTION_DAYS = 1    # PDF-only early cleanup for settled cases
DATA_RETENTION_DAYS          = 30   # Full row cleanup backstop (Option A)

