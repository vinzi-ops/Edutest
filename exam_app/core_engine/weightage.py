"""
exam_app/core_engine/weightage.py

Configurable topic-weightage blueprint.
Maps subject → topics → percentage weights so the engine selects
keywords proportionally, mimicking board-exam importance distribution.

Design note:
  All weights in a subject must sum to 1.0.
  If a topic is missing from the corpus, the engine skips it gracefully.
"""

import random
from typing import Dict, List, Tuple

# ---------------------------------------------------------------------------
# Master Weightage Registry
# Format: { standard: { subject: { topic: weight } } }
# ---------------------------------------------------------------------------
WEIGHTAGE_REGISTRY: Dict[str, Dict[str, Dict[str, float]]] = {

    # -----------------------------------------------------------------------
    # 10th Standard
    # -----------------------------------------------------------------------
    "10": {
        "mathematics": {
            "real_numbers":          0.10,
            "polynomials":           0.10,
            "linear_equations":      0.12,
            "quadratic_equations":   0.12,
            "arithmetic_progressions": 0.10,
            "triangles":             0.10,
            "coordinate_geometry":   0.10,
            "trigonometry":          0.12,
            "statistics":            0.07,
            "probability":           0.07,
        },
        "science": {
            "chemical_reactions":    0.12,
            "acids_bases_salts":     0.10,
            "metals_nonmetals":      0.10,
            "life_processes":        0.12,
            "control_coordination":  0.10,
            "electricity":           0.12,
            "light":                 0.10,
            "heredity_evolution":    0.10,
            "environment":           0.07,
            "natural_resources":     0.07,
        },
        "social_science": {
            "nationalism_india":     0.15,
            "federalism":            0.12,
            "democracy":             0.12,
            "resources_development": 0.12,
            "water_resources":       0.10,
            "agriculture":           0.10,
            "consumer_rights":       0.10,
            "globalisation":         0.10,
            "money_credit":          0.09,
        },
        "english": {
            "prose":                 0.25,
            "poetry":                0.20,
            "grammar":               0.25,
            "writing_skills":        0.15,
            "literature":            0.15,
        },
    },

    # -----------------------------------------------------------------------
    # 11th Standard
    # -----------------------------------------------------------------------
    "11": {
        "mathematics": {
            "sets":                  0.08,
            "relations_functions":   0.10,
            "trigonometric_functions": 0.12,
            "complex_numbers":       0.10,
            "linear_inequalities":   0.08,
            "permutations_combinations": 0.10,
            "binomial_theorem":      0.08,
            "sequences_series":      0.08,
            "straight_lines":        0.10,
            "limits_derivatives":    0.16,
        },
        "physics": {
            "units_measurement":     0.08,
            "motion_straight_line":  0.10,
            "motion_plane":          0.10,
            "laws_of_motion":        0.12,
            "work_energy":           0.10,
            "gravitation":           0.10,
            "mechanical_properties": 0.08,
            "thermal_properties":    0.10,
            "thermodynamics":        0.10,
            "waves":                 0.12,
        },
        "chemistry": {
            "basic_chemistry":       0.08,
            "atomic_structure":      0.10,
            "periodic_table":        0.10,
            "chemical_bonding":      0.12,
            "states_of_matter":      0.10,
            "thermodynamics":        0.10,
            "equilibrium":           0.12,
            "redox_reactions":       0.08,
            "hydrocarbons":          0.10,
            "organic_chemistry":     0.10,
        },
        "biology": {
            "living_world":          0.08,
            "cell_structure":        0.12,
            "biomolecules":          0.10,
            "cell_cycle":            0.10,
            "plant_physiology":      0.15,
            "animal_physiology":     0.15,
            "structural_organisation": 0.10,
            "diversity_living":      0.10,
            "body_fluids":           0.10,
        },
    },

    # -----------------------------------------------------------------------
    # 12th Standard
    # -----------------------------------------------------------------------
    "12": {
        "mathematics": {
            "relations_functions":   0.08,
            "inverse_trigonometry":  0.08,
            "matrices_determinants": 0.10,
            "continuity_differentiability": 0.10,
            "applications_derivatives": 0.10,
            "integrals":             0.12,
            "applications_integrals": 0.08,
            "differential_equations": 0.10,
            "vectors":               0.08,
            "three_d_geometry":      0.08,
            "probability":           0.08,
        },
        "physics": {
            "electrostatics":        0.10,
            "current_electricity":   0.10,
            "magnetic_effects":      0.10,
            "electromagnetic_induction": 0.10,
            "electromagnetic_waves": 0.08,
            "optics":                0.12,
            "dual_nature":           0.08,
            "atoms_nuclei":          0.10,
            "semiconductor_devices": 0.12,
            "communication_systems": 0.10,
        },
        "chemistry": {
            "solid_state":           0.08,
            "solutions":             0.08,
            "electrochemistry":      0.10,
            "chemical_kinetics":     0.10,
            "surface_chemistry":     0.08,
            "p_block_elements":      0.10,
            "d_f_block_elements":    0.08,
            "coordination_compounds": 0.10,
            "haloalkanes":           0.08,
            "alcohols_phenols":      0.08,
            "aldehydes_ketones":     0.08,
            "biomolecules_polymers": 0.04,
        },
        "biology": {
            "sexual_reproduction":   0.10,
            "genetics_evolution":    0.15,
            "biology_human_welfare": 0.10,
            "biotechnology":         0.12,
            "ecology":               0.12,
            "reproduction_organisms": 0.10,
            "molecular_basis":       0.12,
            "microbes_human_welfare": 0.10,
            "organisms_environment": 0.09,
        },
    },
}


class WeightageManager:
    """
    Reads the weightage registry and provides topic sampling
    based on configured percentage weights.
    """

    def __init__(self, standard: str, subject: str):
        self.standard = standard
        self.subject  = subject.lower().replace(' ', '_')
        self._weights = self._load()

    def _load(self) -> Dict[str, float]:
        """Retrieve the weightage map; fall back to uniform if missing."""
        try:
            return WEIGHTAGE_REGISTRY[self.standard][self.subject]
        except KeyError:
            # Unknown subject — return an empty dict; engine will handle gracefully
            return {}

    def get_topics(self) -> List[str]:
        """Return all configured topic names."""
        return list(self._weights.keys())

    def sample_topics(self, n: int) -> List[str]:
        """
        Probabilistically sample `n` topic names according to their weights.
        Topics with higher weights appear more frequently.
        """
        if not self._weights:
            return []

        topics      = list(self._weights.keys())
        weights_arr = list(self._weights.values())

        # random.choices supports weighted sampling with replacement
        sampled = random.choices(topics, weights=weights_arr, k=n)
        return sampled

    def get_weight(self, topic: str) -> float:
        """Return the weight for a specific topic (0.0 if not found)."""
        return self._weights.get(topic, 0.0)

    def proportional_allocation(self, total_questions: int) -> List[Tuple[str, int]]:
        """
        Distribute `total_questions` across topics proportionally.
        Returns a list of (topic, count) tuples.
        """
        if not self._weights:
            return []

        allocation = []
        remaining  = total_questions

        topics   = list(self._weights.keys())
        weights  = list(self._weights.values())
        total_w  = sum(weights)

        for i, (topic, w) in enumerate(zip(topics, weights)):
            if i == len(topics) - 1:
                # Give the remainder to the last topic to avoid rounding loss
                count = remaining
            else:
                count = round((w / total_w) * total_questions)
                count = max(0, min(count, remaining))  # clamp
            remaining -= count
            if count > 0:
                allocation.append((topic, count))

        return allocation
