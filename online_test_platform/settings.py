"""
online_test_platform/settings.py
Django configuration for the Online Test Platform.
Render-ready — reads sensitive values from environment variables.
"""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Security — reads from environment variable on Render,
# falls back to dev key when running locally
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get(
    'SECRET_KEY',
    'django-insecure-replace-this-in-production-with-env-variable'
)

DEBUG = os.environ.get('DEBUG', 'True') == 'True'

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
    'whitenoise.middleware.WhiteNoiseMiddleware',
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
STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Knowledge Base
# ---------------------------------------------------------------------------
KNOWLEDGE_BASE_DIR = BASE_DIR / 'knowledge_base'

# ---------------------------------------------------------------------------
# Session configuration
# ---------------------------------------------------------------------------
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = 3600

# ---------------------------------------------------------------------------
# Email Configuration
# Reads credentials from environment variables on Render.
# Locally it reads from your actual settings below.
# ---------------------------------------------------------------------------
EMAIL_BACKEND       = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST          = 'smtp.gmail.com'
EMAIL_PORT          = 587
EMAIL_USE_TLS       = True
EMAIL_HOST_USER     = os.environ.get('EMAIL_HOST_USER',     'edutest9000@gmail.com')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', 'fltayaqgbbtcyezg')
DEFAULT_FROM_EMAIL  = f'EduTest <{os.environ.get("EMAIL_HOST_USER", "edutest9000@gmail.com")}>'

LOGIN_URL = 'teacher_dashboard:login'

# ---------------------------------------------------------------------------
# Two-Tier Evaluation Thresholds
# ---------------------------------------------------------------------------
DESCRIPTIVE_REVIEW_THRESHOLD_PERCENT = 35
OCR_CONFIDENCE_THRESHOLD             = 70

# ---------------------------------------------------------------------------
# OCR Configuration
# On Render (Linux), Tesseract is installed via build.sh
# and available on PATH — so both values stay None here.
# On your Windows machine, set these to your actual paths.
# ---------------------------------------------------------------------------
TESSERACT_CMD_PATH = os.environ.get('TESSERACT_CMD_PATH', None)
POPPLER_PATH        = os.environ.get('POPPLER_PATH',       None)

# ---------------------------------------------------------------------------
# Data Retention
# ---------------------------------------------------------------------------
EVALUATED_PDF_RETENTION_DAYS = 1
DATA_RETENTION_DAYS          = 30