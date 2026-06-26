"""
exam_app/core_engine/ocr_extractor.py

PHASE 3 — OCR Extraction Module.
Converts scanned or handwritten PDF pages into images, then runs
Tesseract OCR to extract text. This is the FALLBACK path used only
when pdf_extractor.py determines a PDF has no usable text layer
(i.e. it's a photo/scan, not typed text).

Unlike the pdfplumber path (fast, nearly 100% accurate for typed
PDFs), OCR is inherently approximate — especially for handwriting,
mathematical notation, subscripts, and chemical formulas. This
module also returns a CONFIDENCE score (0-100) so the evaluation
pipeline can later factor OCR reliability into its scoring decision,
not just blindly trust whatever text comes out.

═══════════════════════════════════════════════════════════════════
WINDOWS SETUP REQUIRED — this is NOT just a pip install
═══════════════════════════════════════════════════════════════════

  1. Install Tesseract OCR (the actual recognition engine):
     https://github.com/UB-Mannheim/tesseract/wiki
     Run the installer — default path is usually:
     C:\\Program Files\\Tesseract-OCR\\tesseract.exe

  2. Install Poppler (converts PDF pages to images — Tesseract
     cannot read PDFs directly, only images):
     https://github.com/oschwartz10612/poppler-windows/releases
     This is just a ZIP — extract it anywhere, e.g. C:\\poppler\\
     The folder you need is the \\Library\\bin subfolder inside it.

  3. Point Django settings.py at both install locations:
        TESSERACT_CMD_PATH = r'C:\\Program Files\\Tesseract-OCR\\tesseract.exe'
        POPPLER_PATH        = r'C:\\poppler\\Library\\bin'

  No Windows PATH editing is required — both tools are referenced
  by their exact install path directly in code below, the same
  approach we used to sidestep the NLTK path issues earlier.

  If these settings are left as None (e.g. on Linux/Mac where the
  tools are often already on PATH), pytesseract and pdf2image will
  fall back to searching the system PATH automatically.
"""

import logging
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Read optional path configuration from Django settings, if available.
# Wrapped in try/except so this module can still be imported and tested
# outside of a fully configured Django environment.
# ---------------------------------------------------------------------------
try:
    from django.conf import settings
    _TESSERACT_CMD = getattr(settings, 'TESSERACT_CMD_PATH', None)
    _POPPLER_PATH  = getattr(settings, 'POPPLER_PATH', None)
except Exception:
    _TESSERACT_CMD = None
    _POPPLER_PATH  = None

# ---------------------------------------------------------------------------
# Optional OCR library imports — must not crash the whole platform if
# they (or the underlying Tesseract/Poppler binaries) aren't installed.
# ---------------------------------------------------------------------------
try:
    import pytesseract
    from pdf2image import convert_from_path

    if _TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = _TESSERACT_CMD

    _OCR_LIBS_AVAILABLE = True
except ImportError:
    _OCR_LIBS_AVAILABLE = False


@dataclass
class OCRResult:
    """
    Structured result of an OCR extraction attempt.

    Attributes:
        success:            True if any readable text was extracted.
        text:               The combined extracted text from all pages.
        page_count:         Number of pages processed.
        average_confidence: Tesseract's average word-recognition
                            confidence across the whole document,
                            0-100 scale (higher = more reliable).
        page_confidences:   Per-page confidence scores, in case a
                            future feature wants page-level detail.
        error_message:      Human-readable explanation if OCR failed
                            entirely (e.g. Tesseract not installed).
    """
    success:            bool
    text:                str             = ''
    page_count:          int             = 0
    average_confidence:  float           = 0.0
    page_confidences:    List[float]     = field(default_factory=list)
    error_message:       Optional[str]   = None


# DPI for PDF → image conversion. Higher = sharper image = better OCR
# accuracy, but slower processing and more memory. 300 is the
# standard sweet spot used by most OCR pipelines.
_OCR_DPI = 300


def extract_text_via_ocr(file_path: str) -> OCRResult:
    """
    Run OCR on every page of a PDF and return the combined extracted
    text along with a confidence score for how much Tesseract trusts
    its own recognition.

    Args:
        file_path: path to the PDF file on disk (same path used by
                   pdf_extractor.py's pdfplumber attempt).

    Returns:
        OCRResult with extracted text and confidence metadata.
    """
    if not _OCR_LIBS_AVAILABLE:
        return OCRResult(
            success=False,
            error_message=(
                "OCR libraries are not installed. Run: "
                "pip install pytesseract pdf2image --break-system-packages "
                "and make sure Tesseract OCR and Poppler are installed "
                "on the system (see ocr_extractor.py module docstring "
                "for download links and setup steps)."
            ),
        )

    try:
        convert_kwargs = {'dpi': _OCR_DPI}
        if _POPPLER_PATH:
            convert_kwargs['poppler_path'] = _POPPLER_PATH

        images = convert_from_path(file_path, **convert_kwargs)
    except Exception as exc:
        logger.exception("PDF-to-image conversion failed: %s", exc)
        return OCRResult(
            success=False,
            error_message=(
                f"Could not convert PDF pages to images for OCR: {exc}. "
                "This usually means Poppler isn't installed, or its "
                "path isn't configured correctly via POPPLER_PATH "
                "in settings.py."
            ),
        )

    page_texts        = []
    page_confidences  = []

    for page_num, image in enumerate(images, start=1):
        try:
            # image_to_data() returns per-word recognition results,
            # including a confidence score for each word — far more
            # useful than image_to_string(), which only gives raw text.
            ocr_data = pytesseract.image_to_data(
                image, output_type=pytesseract.Output.DICT
            )

            page_text = ' '.join(
                word for word in ocr_data['text'] if word.strip()
            )

            # Tesseract reports -1 confidence for non-text regions
            # (blank space, layout boxes, etc.) — filter those out
            # before averaging so they don't artificially drag the
            # page's confidence score down.
            confidences = [
                float(c) for c in ocr_data['conf']
                if str(c) not in ('-1',)
            ]
            page_confidence = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )

        except Exception as exc:
            logger.warning("OCR failed on page %d: %s", page_num, exc)
            page_text       = ''
            page_confidence = 0.0

        page_texts.append(page_text)
        page_confidences.append(page_confidence)

    full_text = '\n\n'.join(page_texts).strip()
    avg_confidence = (
        sum(page_confidences) / len(page_confidences)
        if page_confidences else 0.0
    )

    return OCRResult(
        success             = bool(full_text),
        text                = full_text,
        page_count          = len(images),
        average_confidence  = round(avg_confidence, 1),
        page_confidences    = [round(c, 1) for c in page_confidences],
    )
