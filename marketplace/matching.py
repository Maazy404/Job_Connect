from abc import ABC, abstractmethod


class MatchingStrategy(ABC):
    @abstractmethod
    def calculate_score(self, freelancer, job):
        """Return a score between zero and one hundred."""


class SkillMatchStrategy(MatchingStrategy):
    def calculate_score(self, freelancer, job):
        required = set(job.get("requiredSkillIds") or [])
        if not required:
            return 0.0
        skills = set(freelancer.get("skillIds") or [])
        return round(len(required & skills) / len(required) * 100, 1)


class WeightedMatchStrategy(MatchingStrategy):
    def __init__(self, weights=None):
        self.weights = weights or {"skill": 0.7, "rate": 0.2, "rating": 0.1}
        if round(sum(self.weights.values()), 8) != 1:
            raise ValueError("Matching weights must sum to 1.")
        if any(value < 0 for value in self.weights.values()):
            raise ValueError("Matching weights cannot be negative.")
        self.skill_strategy = SkillMatchStrategy()

    def calculate_score(self, freelancer, job):
        skill = self.skill_strategy.calculate_score(freelancer, job)
        budget = float(job.get("budget") or 0)
        rate = float(freelancer.get("startingRate") or 0)
        if budget <= 0:
            rate_score = 50
        elif rate <= 0:
            rate_score = 70
        elif rate <= budget:
            rate_score = 100
        else:
            rate_score = max(0, (1 - (rate - budget) / budget) * 100)
        rating_score = min(100, max(0, float(freelancer.get("avgRating") or 0) * 20))
        score = (
            self.weights["skill"] * skill
            + self.weights["rate"] * rate_score
            + self.weights["rating"] * rating_score
        )
        return round(min(100, max(0, score)), 1)
