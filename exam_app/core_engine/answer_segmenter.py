"""
exam_app/core_engine/answer_segmenter.py

PHASE B — Answer Segmentation Module.

A single PDF contains answers to ALL questions in one continuous block
of text. Before we can score each question individually, we need to
figure out which part of the text answers which question.

Two modes are supported:

  MODE A — LABELLED ANSWERS (preferred, more accurate)
    If the student writes "Q1", "Question 2", "Answer 3)" etc. before
    each answer, we can split the text precisely and score each
    question against only its own answer segment.

  MODE B — GLOBAL FALLBACK (always works, less precise)
    If no clear question markers are found (student just wrote
    continuous prose), we cannot reliably tell where one answer ends
    and the next begins. In this case, the WHOLE PDF text is checked
    against EVERY question's expected keywords. A student who covered
    all topics somewhere in their answer still gets credit, just with
    less precision about which specific question they answered well.

This graceful fallback means the evaluator never breaks just because
a student didn't follow a strict format — it just gets less precise.
"""

import re
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Regex patterns that recognise common ways students label their answers.
# Matched at the start of a line (after optional whitespace).
# Covers: "Q1", "Q1.", "Q1)", "Question 1", "Question 1:", "Answer 1",
#         "A1", "1.", "1)"
# ---------------------------------------------------------------------------
_QUESTION_MARKER_PATTERN = re.compile(
    r'^\s*(?:Q(?:uestion)?\.?\s*|A(?:nswer)?\.?\s*)?(\d{1,2})\s*[\.\):\-]?\s*',
    re.IGNORECASE | re.MULTILINE,
)

# Minimum number of distinct question numbers we need to find before we
# trust the labelling enough to use Mode A. One stray number isn't enough
# evidence — could just be a date or a random digit in the text.
_MIN_MARKERS_FOR_LABELLED_MODE = 2


def segment_answers(full_text: str, question_ids: List[int]) -> Dict[int, str]:
    """
    Split the extracted PDF text into per-question answer chunks.

    Args:
        full_text:    the complete text extracted from the student's PDF
        question_ids: the list of question IDs from this test session
                      (used to validate which markers are plausible)

    Returns:
        A dict mapping question_id → answer text for that question.
        If labelled segmentation isn't possible, EVERY question_id maps
        to the SAME full_text (global fallback mode) — the caller can
        detect this by checking if all values are identical.
    """
    if not full_text or not full_text.strip():
        return {qid: '' for qid in question_ids}

    matches = list(_QUESTION_MARKER_PATTERN.finditer(full_text))

    # Filter matches to only those whose number plausibly matches a
    # real question ID in this session (avoids false positives from
    # random numbers appearing in the student's prose).
    valid_matches = [
        m for m in matches
        if int(m.group(1)) in question_ids
    ]

    if len(valid_matches) < _MIN_MARKERS_FOR_LABELLED_MODE:
        # MODE B — Global fallback: not enough reliable markers found.
        return {qid: full_text for qid in question_ids}

    # MODE A — Labelled answers found. Slice the text between each
    # marker and the next one (or end of text for the last marker).
    segments: Dict[int, str] = {}
    for i, match in enumerate(valid_matches):
        qid        = int(match.group(1))
        chunk_start = match.end()
        chunk_end   = (
            valid_matches[i + 1].start()
            if i + 1 < len(valid_matches)
            else len(full_text)
        )
        answer_chunk = full_text[chunk_start:chunk_end].strip()

        # If the same question number appears twice (rare formatting
        # quirk), keep the longer of the two chunks rather than
        # overwriting with a shorter/blank one.
        if qid in segments and len(segments[qid]) >= len(answer_chunk):
            continue
        segments[qid] = answer_chunk

    # Any question ID that never got a labelled chunk falls back to
    # the full text, so it still gets evaluated rather than scoring zero
    # purely due to a missing label.
    for qid in question_ids:
        if qid not in segments or not segments[qid]:
            segments[qid] = full_text

    return segments


def is_labelled_mode(segments: Dict[int, str]) -> bool:
    """
    Helper to check whether segmentation actually found distinct
    per-question chunks (Mode A) or fell back to the same global
    text for every question (Mode B).

    Useful for the evaluator to report confidence in its feedback
    (e.g. "Note: answers weren't clearly labelled, so scoring is
    based on your overall submission" if Mode B was used).
    """
    texts = list(segments.values())
    if len(texts) <= 1:
        return True
    # If all segments are character-for-character identical, that
    # means the fallback path filled every question with full_text.
    return len(set(texts)) > 1
