"""
exam_app/core_engine/knowledge_bank.py

Knowledge Bank Interface.
Reads subject-specific plain-text corpus files and extracts keyword/concept
vectors using NLTK. No AI API is used — all analysis is local and rule-based.

File naming convention:
    knowledge_base/<standard>/<subject>.txt
    e.g.  knowledge_base/10/science.txt

Corpus format (human-curated):
    Each line is a self-contained fact or definition.
    Topic sections are demarcated by lines starting with '##':
        ## chemical_reactions
        A chemical reaction involves the transformation of reactants into products.
        ...

Phase 2 hook:
    The `KnowledgeBank.keyword_vectors` property returns a plain Python dict
    that a future embedding model can replace with dense vector representations.
"""

import os
import re
import string
from collections import defaultdict
from typing import Dict, List, Tuple, Optional
from django.conf import settings

# ---------------------------------------------------------------------------
# Optional NLTK imports — graceful fallback if not downloaded yet
# ---------------------------------------------------------------------------
try:
    import nltk
    from nltk.tokenize import word_tokenize, sent_tokenize
    from nltk.corpus import stopwords
    from nltk.stem import WordNetLemmatizer

    # Ensure required NLTK data packages are present.
    # Each package lives in a different subdirectory inside nltk_data.
    # We catch both LookupError AND OSError because different NLTK
    # versions raise different exceptions when data is missing.
    _NLTK_DATA = [
        ('punkt',                      'tokenizers/punkt'),
        ('punkt_tab',                  'tokenizers/punkt_tab'),
        ('stopwords',                  'corpora/stopwords'),
        ('wordnet',                    'corpora/wordnet'),
        ('averaged_perceptron_tagger', 'taggers/averaged_perceptron_tagger'),
    ]
    for _pkg, _path in _NLTK_DATA:
        try:
            nltk.data.find(_path)
        except (LookupError, OSError):
            try:
                nltk.download(_pkg, quiet=True)
            except Exception:
                pass  # Offline environment — rely on fallback

    _STOP_WORDS = set(stopwords.words('english'))
    _LEMMATIZER = WordNetLemmatizer()
    _NLTK_AVAILABLE = True

except ImportError:
    _NLTK_AVAILABLE = False
    _STOP_WORDS = set()
    _LEMMATIZER = None


# ---------------------------------------------------------------------------
# Additional domain-agnostic stop words (board-exam style)
# ---------------------------------------------------------------------------
_EXTRA_STOPS = {
    'also', 'called', 'known', 'defined', 'refers', 'given', 'made',
    'used', 'form', 'type', 'kind', 'part', 'process', 'way', 'example',
    'means', 'result', 'related', 'term', 'like', 'often', 'usually',
    'commonly', 'however', 'therefore', 'thus', 'hence', 'among', 'first',
    'two', 'three', 'one', 'four', 'five', 'main', 'major', 'important',
    'different', 'various', 'certain', 'another', 'other', 'many', 'much',
}
_ALL_STOPS = _STOP_WORDS | _EXTRA_STOPS | set(string.punctuation)


class KnowledgeBank:
    """
    Loads a corpus file, organises facts by topic, and extracts candidate
    keywords. The keyword list is the vocabulary pool for the engine.

    Usage:
        kb = KnowledgeBank(standard='10', subject='science')
        keywords = kb.get_keywords_for_topic('chemical_reactions', n=10)
        sentences = kb.get_sentences_for_topic('chemical_reactions')
    """

    def __init__(self, standard: str, subject: str):
        self.standard = standard
        self.subject  = subject.lower().replace(' ', '_')
        self._corpus_path = self._resolve_path()
        self._topic_sentences: Dict[str, List[str]] = defaultdict(list)
        self._topic_keywords:  Dict[str, List[str]] = defaultdict(list)
        self._load_corpus()

    # ------------------------------------------------------------------
    # Path resolution
    # ------------------------------------------------------------------

    def _resolve_path(self) -> Optional[str]:
        """Build the absolute path to the corpus file."""
        base = getattr(settings, 'KNOWLEDGE_BASE_DIR', None)
        if base is None:
            return None
        path = os.path.join(str(base), self.standard, f'{self.subject}.txt')
        return path if os.path.isfile(path) else None

    # ------------------------------------------------------------------
    # Corpus loading
    # ------------------------------------------------------------------

    def _load_corpus(self):
        """
        Parse the corpus file into per-topic sentence lists.
        Falls back to empty dicts if the file doesn't exist.
        """
        if not self._corpus_path:
            return

        current_topic = 'general'
        with open(self._corpus_path, 'r', encoding='utf-8') as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith('#!'):   # comments
                    continue
                if line.startswith('##'):               # topic header
                    current_topic = (
                        line.lstrip('#').strip().lower().replace(' ', '_')
                    )
                    continue
                if line:
                    self._topic_sentences[current_topic].append(line)

        # Build keyword lists per topic
        for topic, sentences in self._topic_sentences.items():
            self._topic_keywords[topic] = self._extract_keywords(sentences)

    # ------------------------------------------------------------------
    # Keyword extraction (TF-style, rule-based, no ML)
    # ------------------------------------------------------------------

    def _tokenize(self, text: str) -> List[str]:
        """Tokenize text with NLTK or a simple split fallback."""
        if _NLTK_AVAILABLE:
            return word_tokenize(text.lower())
        return re.findall(r'\b[a-z][a-z\-]{2,}\b', text.lower())

    def _lemmatize(self, word: str) -> str:
        if _NLTK_AVAILABLE and _LEMMATIZER:
            return _LEMMATIZER.lemmatize(word)
        return word

    def _score_token(self, token: str, all_tokens: List[str]) -> float:
        """
        Simple term-frequency score for ranking candidate keywords.
        Higher-frequency, non-stop, longer tokens score higher.
        """
        if token in _ALL_STOPS or len(token) < 3:
            return 0.0
        if not token.isalpha():
            return 0.0
        tf = all_tokens.count(token) / max(len(all_tokens), 1)
        length_bonus = min(len(token) / 12.0, 1.0)   # longer words get slight boost
        return tf + length_bonus * 0.05

    def _extract_keywords(self, sentences: List[str],
                          max_keywords: int = 40) -> List[str]:
        """
        Extract ranked keyword candidates from a list of sentences.
        Returns the top `max_keywords` unique tokens by score.
        """
        all_tokens = []
        for sentence in sentences:
            tokens = self._tokenize(sentence)
            lemmatised = [self._lemmatize(t) for t in tokens]
            all_tokens.extend(lemmatised)

        # Score unique tokens
        unique = set(all_tokens)
        scored = {
            token: self._score_token(token, all_tokens)
            for token in unique
        }

        # Sort by score descending, remove zero-score tokens
        ranked = sorted(
            [(t, s) for t, s in scored.items() if s > 0],
            key=lambda x: x[1],
            reverse=True
        )
        return [t for t, _ in ranked[:max_keywords]]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_topics(self) -> List[str]:
        """Return all topic names found in the corpus."""
        return list(self._topic_sentences.keys())

    def get_sentences_for_topic(self, topic: str) -> List[str]:
        """Return all corpus sentences for a topic."""
        return self._topic_sentences.get(topic, [])

    def get_keywords_for_topic(self, topic: str,
                               n: int = 10) -> List[str]:
        """Return the top-n keywords for a topic."""
        return self._topic_keywords.get(topic, [])[:n]

    def get_all_keywords(self) -> Dict[str, List[str]]:
        """Return the full keyword dictionary (all topics)."""
        return dict(self._topic_keywords)

    @property
    def keyword_vectors(self) -> Dict[str, List[str]]:
        """
        PHASE 2 HOOK:
        Currently returns raw keyword lists. A Phase 2 embedding model
        can override this property to return dense float vectors instead,
        enabling semantic similarity search without changing the engine API.
        """
        return self.get_all_keywords()

    def is_loaded(self) -> bool:
        """Returns True if corpus was found and loaded successfully."""
        return bool(self._topic_sentences)