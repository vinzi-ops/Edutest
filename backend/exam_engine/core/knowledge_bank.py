"""
knowledge_bank.py
─────────────────
Reads subject-specific text files from the knowledge base directory and parses
them into structured topic → keyword/sentence data structures.

Design contract:
    KnowledgeBank.load(standard, subject)  →  List[TopicData]

Each TopicData contains:
    - topic_name    : str
    - sentences     : List[str]   (individual sentences from the corpus)
    - keywords      : List[str]   (significant content words, TF-IDF scored)
    - tfidf_scores  : Dict[str, float]

No external AI APIs are used. Pure Python + optional nltk for tokenization.
Phase 2 hook: a richer semantic embedding layer can replace keyword extraction
               without touching the rest of the pipeline.
"""

import re
import math
import string
import logging
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from collections import Counter

logger = logging.getLogger(__name__)

# ─── Stop words (curated for Indian academic science/math texts) ──────────────
STOP_WORDS: set = {
    'a', 'an', 'the', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
    'should', 'may', 'might', 'shall', 'can', 'need', 'dare', 'ought',
    'used', 'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from',
    'as', 'into', 'through', 'during', 'including', 'until', 'against',
    'among', 'throughout', 'of', 'while', 'per', 'its', 'their', 'our',
    'and', 'but', 'or', 'nor', 'so', 'yet', 'both', 'either', 'neither',
    'not', 'only', 'own', 'same', 'than', 'too', 'very', 's', 't', 'just',
    'it', 'this', 'that', 'these', 'those', 'i', 'we', 'you', 'he', 'she',
    'they', 'me', 'him', 'her', 'us', 'them', 'what', 'which', 'who',
    'when', 'where', 'why', 'how', 'all', 'each', 'every', 'both', 'few',
    'more', 'most', 'other', 'some', 'such', 'no', 'up', 'out', 'if',
    'about', 'two', 'one', 'called', 'also', 'between', 'because', 'then',
    'there', 'after', 'before', 'given', 'any', 'example', 'examples',
}


@dataclass
class TopicData:
    """Structured container for a single topic parsed from the knowledge base."""
    topic_name: str
    sentences: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    tfidf_scores: Dict[str, float] = field(default_factory=dict)

    def get_top_keywords(self, n: int = 10) -> List[str]:
        """Return top-n keywords sorted by TF-IDF score."""
        sorted_kw = sorted(
            self.tfidf_scores.items(), key=lambda x: x[1], reverse=True
        )
        return [kw for kw, _ in sorted_kw[:n]]


class KnowledgeBank:
    """
    Loads and processes subject corpus text files.

    File format expected (knowledge_base/<standard>/<subject>.txt):
        TOPIC: <Topic Name>
        <Sentence 1.>
        <Sentence 2.>
        ...
        (blank line separates topics)
    """

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir

    # ── Public API ────────────────────────────────────────────────────────────

    def load(self, standard: str, subject: str) -> List[TopicData]:
        """
        Load and parse the corpus for a given standard and subject.

        Args:
            standard: e.g. '10th', '11th', '12th'
            subject:  e.g. 'science', 'mathematics', 'physics'

        Returns:
            List of TopicData objects, one per topic found in the file.

        Raises:
            FileNotFoundError: if the knowledge base file doesn't exist.
        """
        file_path = self.base_dir / standard.lower() / f"{subject.lower()}.txt"

        if not file_path.exists():
            raise FileNotFoundError(
                f"Knowledge base not found: {file_path}. "
                f"Please create the file with TOPIC: headings."
            )

        raw_text = file_path.read_text(encoding='utf-8')
        topics = self._parse_topics(raw_text)
        topics = self._compute_tfidf(topics)

        logger.info(
            "KnowledgeBank loaded %d topics from %s/%s",
            len(topics), standard, subject
        )
        return topics

    def get_available_subjects(self, standard: str) -> List[str]:
        """Return a list of subjects available for a given standard."""
        folder = self.base_dir / standard.lower()
        if not folder.exists():
            return []
        return [f.stem for f in folder.glob('*.txt')]

    # ── Private helpers ───────────────────────────────────────────────────────

    def _parse_topics(self, raw_text: str) -> List[TopicData]:
        """Split raw text into TopicData blocks by 'TOPIC:' markers."""
        topics: List[TopicData] = []
        blocks = re.split(r'\n(?=TOPIC:)', raw_text.strip())

        for block in blocks:
            lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
            if not lines:
                continue

            # First line must be the TOPIC header
            header_match = re.match(r'^TOPIC:\s*(.+)$', lines[0], re.IGNORECASE)
            if not header_match:
                continue

            topic_name = header_match.group(1).strip()
            body = ' '.join(lines[1:])

            # Split body into sentences
            sentences = self._split_sentences(body)

            topics.append(TopicData(
                topic_name=topic_name,
                sentences=sentences,
                keywords=self._extract_keywords(sentences),
            ))

        return topics

    def _split_sentences(self, text: str) -> List[str]:
        """Naive sentence splitter – handles abbreviations reasonably well."""
        # Protect common abbreviations
        text = re.sub(r'\b([A-Z][a-z])\.\s', r'\1[DOT] ', text)
        # Split on sentence-ending punctuation
        raw_sentences = re.split(r'(?<=[.!?])\s+', text)
        sentences = []
        for s in raw_sentences:
            s = s.replace('[DOT]', '.').strip()
            if len(s.split()) >= 4:   # ignore fragments
                sentences.append(s)
        return sentences

    def _extract_keywords(self, sentences: List[str]) -> List[str]:
        """
        Extract significant content words from sentences.
        Returns a deduplicated, lowercased list ordered by frequency.
        """
        words: List[str] = []
        for sent in sentences:
            tokens = self._tokenize(sent)
            words.extend(tokens)

        # Count frequencies and filter stop words + short tokens
        freq = Counter(words)
        keywords = [
            word for word, _ in freq.most_common()
            if word not in STOP_WORDS and len(word) > 2
        ]
        return keywords

    def _tokenize(self, text: str) -> List[str]:
        """Lowercase and tokenize, stripping punctuation."""
        text = text.lower()
        text = re.sub(r"[''`]s\b", '', text)   # possessives
        text = text.translate(str.maketrans('', '', string.punctuation))
        return text.split()

    def _compute_tfidf(self, topics: List[TopicData]) -> List[TopicData]:
        """
        Compute TF-IDF scores for each keyword within its topic, across all topics.

        TF  = term frequency within the topic's sentences
        IDF = log(total_topics / topics_containing_term)
        """
        total = len(topics)
        if total == 0:
            return topics

        # Build per-topic term frequency maps
        topic_tf_maps: List[Dict[str, float]] = []
        for t in topics:
            tokens = []
            for sent in t.sentences:
                tokens.extend(self._tokenize(sent))
            freq = Counter(tokens)
            total_tokens = sum(freq.values()) or 1
            tf_map = {
                word: count / total_tokens
                for word, count in freq.items()
                if word not in STOP_WORDS and len(word) > 2
            }
            topic_tf_maps.append(tf_map)

        # Count document frequency (how many topics contain each word)
        df: Dict[str, int] = Counter()
        for tf_map in topic_tf_maps:
            for word in tf_map:
                df[word] += 1

        # Compute and assign TF-IDF scores
        for i, topic in enumerate(topics):
            tf_map = topic_tf_maps[i]
            tfidf: Dict[str, float] = {}
            for word, tf in tf_map.items():
                idf = math.log((1 + total) / (1 + df.get(word, 0))) + 1
                tfidf[word] = round(tf * idf, 6)
            topic.tfidf_scores = tfidf
            # Re-order keywords by TF-IDF score
            topic.keywords = topic.get_top_keywords(30)

        return topics
