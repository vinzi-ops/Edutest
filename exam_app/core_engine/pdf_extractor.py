"""
exam_app/core_engine/pdf_extractor.py

PHASE B/3 — PDF Text Extraction Module.
Converts a student's uploaded PDF answer sheet into plain text so the
keyword evaluator can analyse it.

Two extraction strategies are supported, tried in order:

  1. DIGITAL TEXT EXTRACTION (primary, tried first)
     For PDFs created by typing (Word export, Google Docs export,
     typed directly into a PDF form). Uses pdfplumber to pull the
     actual text layer out of the PDF. Fast and nearly 100% accurate.

  2. OCR FALLBACK (Phase 3 — automatic, only when needed)
     For PDFs that are photographs of handwritten pages, where
     pdfplumber finds little or no real text layer. Automatically
     hands off to ocr_extractor.py, which converts each page to an
     image and runs Tesseract OCR on it. OCR is inherently less
     accurate than reading a real text layer — especially for
     handwriting and mathematical notation — so the result also
     carries a confidence score the evaluator can factor into its
     scoring decision.

Design note — why this matters architecturally:
  Both strategies return the SAME ExtractionResult shape. Everything
  downstream (answer_segmenter.py, keyword_evaluator.py, etc.) reads
  `.text` and `.success` without caring whether the text came from a
  real text layer or from OCR. This is exactly why Phase B was built
  with a clean extraction/scoring separation — OCR slots in as a
  fallback without requiring any changes to the scoring pipeline.
"""

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional pdfplumber import — the engine must not crash if it's missing
# ---------------------------------------------------------------------------
try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    _PDFPLUMBER_AVAILABLE = False


@dataclass
class ExtractionResult:
    """
    Structured result of a PDF text extraction attempt.

    Attributes:
        success:        True if usable text was extracted (by either
                        strategy).
        text:           The extracted plain text (empty string if none
                        found).
        page_count:     Number of pages in the PDF.
        is_scanned:     True if the PDF had no real text layer (i.e.
                        it's a photo/scan, regardless of whether OCR
                        then succeeded in reading it).
        ocr_used:       True if the text came from OCR rather than a
                        real PDF text layer. Lets downstream code (and
                        Step 4's flagging logic) know this text is
                        inherently less reliable.
        ocr_confidence: Tesseract's average confidence score (0-100)
                        if OCR was used; None otherwise. Lower scores
                        mean the extracted text is less trustworthy.
        error_message:  Human-readable explanation if extraction
                        failed entirely (neither strategy worked).
    """
    success:        bool
    text:            str
    page_count:      int            = 0
    is_scanned:      bool           = False
    ocr_used:        bool           = False
    ocr_confidence:  Optional[float] = None
    error_message:   Optional[str]  = None


# Minimum characters per page below which we suspect the PDF is a scan
# rather than typed text. A typed answer page usually has hundreds of
# characters; a blank or image-only page has none.
_MIN_CHARS_PER_PAGE_THRESHOLD = 20


def extract_text_from_pdf(file_path: str) -> ExtractionResult:
    """
    Extract all text from a PDF file, trying a real text layer first
    (pdfplumber) and automatically falling back to OCR if the PDF
    appears to be a scan with no usable text layer.

    Args:
        file_path: absolute or relative path to the PDF file on disk
                   (e.g. the path Django saved the upload to).

    Returns:
        ExtractionResult with the extracted text and metadata.
    """
    if not _PDFPLUMBER_AVAILABLE:
        return ExtractionResult(
            success=False,
            text='',
            error_message=(
                "pdfplumber is not installed. Run: "
                "pip install pdfplumber --break-system-packages"
            ),
        )

    try:
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            page_texts = []

            for page in pdf.pages:
                # extract_text() returns None if the page has no text layer
                page_text = page.extract_text() or ''
                page_texts.append(page_text)

            full_text = '\n\n'.join(page_texts).strip()

            # Heuristic: if average characters-per-page is very low,
            # this PDF is almost certainly a scanned image, not typed text.
            avg_chars_per_page = len(full_text) / max(page_count, 1)
            is_scanned = avg_chars_per_page < _MIN_CHARS_PER_PAGE_THRESHOLD

            if not is_scanned:
                # Typed text layer found — the fast, accurate path.
                # Same as the original Phase B behaviour, unchanged.
                return ExtractionResult(
                    success=True,
                    text=full_text,
                    page_count=page_count,
                    is_scanned=False,
                )

            # ── PHASE 3: automatic OCR fallback ──────────────────────
            # No usable text layer found — this is likely a scanned or
            # handwritten page. Rather than giving up immediately, try
            # OCR before routing to manual review.
            logger.info(
                "No text layer found in %s — falling back to OCR.",
                file_path,
            )

            from .ocr_extractor import extract_text_via_ocr
            ocr_result = extract_text_via_ocr(file_path)

            if ocr_result.success:
                return ExtractionResult(
                    success         = True,
                    text            = ocr_result.text,
                    page_count      = ocr_result.page_count,
                    is_scanned      = True,
                    ocr_used        = True,
                    ocr_confidence  = ocr_result.average_confidence,
                )

            # Neither a text layer NOR OCR could extract anything
            # usable — only now do we give up and route to manual review.
            return ExtractionResult(
                success     = False,
                text        = ocr_result.text,
                page_count  = page_count,
                is_scanned  = True,
                error_message = ocr_result.error_message or (
                    "This PDF appears to be a scanned or handwritten "
                    "document, and automated text recognition (OCR) "
                    "could not extract readable text either. This "
                    "submission will be routed for manual teacher "
                    "review instead."
                ),
            )

    except Exception as exc:
        logger.exception("PDF extraction failed for %s: %s", file_path, exc)
        return ExtractionResult(
            success=False,
            text='',
            error_message=f"Could not read PDF file: {exc}",
        )
