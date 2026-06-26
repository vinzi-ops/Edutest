"""
weightage.py
────────────
Configurable blueprint that maps subjects and topics to weightage percentages,
ensuring the question generator selects concepts proportionally (just like a
real exam blueprint).

Usage:
    wm = WeightageManager()
    blueprint = wm.get_blueprint('10th', 'science')
    # Returns: {'Chemical Reactions and Equations': 0.25, 'Acids, Bases and Salts': 0.25, ...}

Phase 2 hook: This module can be extended to load blueprints from the database
              (e.g. from official CBSE/Tamil Nadu Board exam blueprints scraped
               or manually entered by teachers).
"""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from exam_engine.core.knowledge_bank import TopicData

logger = logging.getLogger(__name__)


# ─── Static Blueprint Registry ────────────────────────────────────────────────
# Format: { standard: { subject: { topic_keyword_fragment: weight_0_to_1 } } }
# Topic keyword fragments are matched case-insensitively against parsed topics.
# Weights within a subject SHOULD sum to 1.0; the manager normalises if they don't.

STATIC_BLUEPRINTS: Dict[str, Dict[str, Dict[str, float]]] = {
    '10th': {
        'science': {
            'chemical reactions': 0.25,
            'acids': 0.25,
            'metals': 0.25,
            'life processes': 0.25,
        },
        'mathematics': {
            'real numbers': 0.20,
            'polynomials': 0.20,
            'quadratic': 0.25,
            'triangles': 0.20,
            'coordinate': 0.15,
        },
        'social science': {
            'history': 0.25,
            'geography': 0.25,
            'civics': 0.25,
            'economics': 0.25,
        },
        'english': {
            'grammar': 0.30,
            'comprehension': 0.30,
            'writing': 0.20,
            'literature': 0.20,
        },
    },
    '11th': {
        'physics': {
            'laws of motion': 0.30,
            'work, energy': 0.30,
            'waves': 0.20,
            'thermodynamics': 0.20,
        },
        'chemistry': {
            'atomic structure': 0.25,
            'periodic table': 0.25,
            'chemical bonding': 0.25,
            'states of matter': 0.25,
        },
        'mathematics': {
            'sets': 0.20,
            'trigonometry': 0.25,
            'algebra': 0.25,
            'coordinate geometry': 0.30,
        },
        'biology': {
            'cell structure': 0.25,
            'plant kingdom': 0.25,
            'animal kingdom': 0.25,
            'biomolecules': 0.25,
        },
    },
    '12th': {
        'physics': {
            'electrostatics': 0.25,
            'current electricity': 0.20,
            'magnetism': 0.20,
            'optics': 0.20,
            'modern physics': 0.15,
        },
        'chemistry': {
            'solid state': 0.20,
            'electrochemistry': 0.20,
            'chemical kinetics': 0.20,
            'polymers': 0.20,
            'biomolecules': 0.20,
        },
        'mathematics': {
            'relations': 0.15,
            'calculus': 0.35,
            'vectors': 0.20,
            'probability': 0.30,
        },
        'biology': {
            'genetics': 0.30,
            'dna': 0.25,
            'evolution': 0.20,
            'human physiology': 0.25,
        },
    },
}


@dataclass
class WeightedTopic:
    """A topic with its allocated question quota."""
    topic: TopicData
    weight: float          # 0.0 – 1.0 proportion
    question_quota: int    # absolute number of questions to generate


class WeightageManager:
    """
    Resolves topic weightage for a given standard/subject and calculates
    how many questions should be drawn from each topic.
    """

    def __init__(self, blueprints: Optional[Dict] = None):
        """
        Args:
            blueprints: Optional custom blueprint dict overriding STATIC_BLUEPRINTS.
                        Useful for unit tests or dynamic DB-driven blueprints.
        """
        self._blueprints = blueprints or STATIC_BLUEPRINTS

    # ── Public API ────────────────────────────────────────────────────────────

    def get_blueprint(self, standard: str, subject: str) -> Dict[str, float]:
        """
        Retrieve and normalise the weight map for a standard/subject pair.

        Returns:
            Dict mapping topic-fragment → normalised weight (summing to 1.0)
        """
        std = standard.lower()
        subj = subject.lower()

        raw = (
            self._blueprints
            .get(std, {})
            .get(subj, {})
        )

        if not raw:
            logger.warning(
                "No blueprint found for %s/%s – using equal weights.", standard, subject
            )
            return {}

        return self._normalise(raw)

    def allocate(
        self,
        topics: List[TopicData],
        standard: str,
        subject: str,
        total_questions: int,
    ) -> List[WeightedTopic]:
        """
        Match parsed topics against the blueprint and compute per-topic question quotas.

        Topics not matched by any blueprint fragment receive equal shares of the
        remaining unallocated question budget.

        Args:
            topics:           Parsed TopicData list from KnowledgeBank.
            standard:         e.g. '10th'
            subject:          e.g. 'science'
            total_questions:  Total questions for the test.

        Returns:
            List of WeightedTopic, sorted descending by weight.
        """
        blueprint = self.get_blueprint(standard, subject)
        weighted: List[WeightedTopic] = []
        matched_indices = set()

        # ── Step 1: Match topics to blueprint fragments ─────────────────────
        for fragment, weight in blueprint.items():
            for idx, topic in enumerate(topics):
                if fragment.lower() in topic.topic_name.lower():
                    matched_indices.add(idx)
                    quota = max(1, round(weight * total_questions))
                    weighted.append(WeightedTopic(
                        topic=topic,
                        weight=weight,
                        question_quota=quota,
                    ))
                    break  # first match per fragment

        # ── Step 2: Handle unmatched topics (equal share of remainder) ──────
        unmatched = [t for i, t in enumerate(topics) if i not in matched_indices]
        if unmatched:
            allocated = sum(wt.question_quota for wt in weighted)
            remainder = max(0, total_questions - allocated)
            share_weight = 1.0 / len(unmatched) if unmatched else 0
            for topic in unmatched:
                quota = max(1, remainder // len(unmatched))
                weighted.append(WeightedTopic(
                    topic=topic,
                    weight=share_weight,
                    question_quota=quota,
                ))

        # ── Step 3: Adjust to exactly hit total_questions ───────────────────
        weighted = self._adjust_quotas(weighted, total_questions)

        return sorted(weighted, key=lambda wt: wt.weight, reverse=True)

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _normalise(weights: Dict[str, float]) -> Dict[str, float]:
        """Normalise weights so they sum to exactly 1.0."""
        total = sum(weights.values())
        if total == 0:
            return weights
        return {k: v / total for k, v in weights.items()}

    @staticmethod
    def _adjust_quotas(
        weighted: List[WeightedTopic], target: int
    ) -> List[WeightedTopic]:
        """
        Tiny rounding fixer: add/subtract from the highest-weight topic so
        total quotas exactly equal the target question count.
        """
        current_total = sum(wt.question_quota for wt in weighted)
        diff = target - current_total

        if diff != 0 and weighted:
            # Adjust the first (highest-weight) topic
            weighted[0] = WeightedTopic(
                topic=weighted[0].topic,
                weight=weighted[0].weight,
                question_quota=max(1, weighted[0].question_quota + diff),
            )
        return weighted
