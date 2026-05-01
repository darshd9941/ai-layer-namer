"""Confidence scoring for suggested names, low-confidence flags for manual review."""

from dataclasses import dataclass
from typing import Optional
from namer import LayerMetadata


@dataclass
class ConfidenceReport:
    """Detailed confidence breakdown for a naming suggestion."""
    score: float
    level: str  # "high", "medium", "low"
    factors: dict
    needs_review: bool
    message: str


class ConfidenceScorer:
    """Scores and categorizes confidence levels for AI-generated layer names."""

    def __init__(self, high_threshold: float = 0.7, low_threshold: float = 0.4):
        self.high_threshold = high_threshold
        self.low_threshold = low_threshold

    def _compute_metadata_bonus(self, metadata: Optional[LayerMetadata]) -> float:
        """Compute a bonus factor based on how informative the metadata is."""
        if metadata is None:
            return 0.0

        bonus = 0.0

        if metadata.layer_type and metadata.layer_type != "pixel":
            bonus += 0.02
        if metadata.width > 0 and metadata.height > 0:
            bonus += 0.01
        if metadata.opacity < 100:
            bonus += 0.01
        if metadata.has_effects:
            bonus += 0.01
        if metadata.child_count > 0:
            bonus += 0.02

        return min(bonus, 0.1)

    def score(self, raw_confidence: float, metadata: Optional[LayerMetadata] = None) -> ConfidenceReport:
        """Score a naming suggestion with metadata context.

        Args:
            raw_confidence: The raw confidence from the AI model (0.0-1.0).
            metadata: Optional layer metadata for bonus scoring.

        Returns:
            ConfidenceReport with level, factors, and review flag.
        """
        factors = {
            "raw_confidence": raw_confidence,
            "metadata_bonus": 0.0,
        }

        metadata_bonus = self._compute_metadata_bonus(metadata)
        adjusted = min(raw_confidence + metadata_bonus, 1.0)
        factors["metadata_bonus"] = metadata_bonus
        factors["adjusted_confidence"] = adjusted

        if adjusted >= self.high_threshold:
            level = "high"
            needs_review = False
            message = "Confidence is high. Auto-rename recommended."
        elif adjusted >= self.low_threshold:
            level = "medium"
            needs_review = True
            message = "Confidence is moderate. Review suggested name before applying."
        else:
            level = "low"
            needs_review = True
            message = "Confidence is low. Manual naming recommended."

        return ConfidenceReport(
            score=adjusted,
            level=level,
            factors=factors,
            needs_review=needs_review,
            message=message,
        )

    def batch_score(self, results: list, metadata_list: Optional[list] = None) -> list:
        """Score a batch of results."""
        reports = []
        for i, result in enumerate(results):
            meta = metadata_list[i] if metadata_list else None
            if hasattr(result, "confidence"):
                reports.append(self.score(result.confidence, meta))
            else:
                reports.append(self.score(result, meta))
        return reports

    def filter_by_confidence(self, results: list, min_confidence: float = 0.7) -> list:
        """Filter results to only those meeting the minimum confidence threshold."""
        return [r for r in results if r.confidence >= min_confidence]

    def categorize_batch(self, results: list) -> dict:
        """Categorize batch results into confidence tiers."""
        categorized = {"high": [], "medium": [], "low": []}

        for result in results:
            report = self.score(result.confidence)
            categorized[report.level].append((result, report))

        return categorized
