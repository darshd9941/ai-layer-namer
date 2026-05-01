"""Batch rename: processes all layers in a PSD, respects hierarchy, confidence threshold."""

import json
import os
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

from namer import LayerNamer, LayerMetadata, NamerResult
from confidence import ConfidenceScorer, ConfidenceReport


@dataclass
class BatchConfig:
    """Configuration for batch processing."""
    confidence_threshold: float = 0.7
    low_confidence_threshold: float = 0.4
    skip_locked: bool = True
    skip_hidden: bool = False
    skip_groups: bool = False
    preserve_original_names: bool = False
    dry_run: bool = False
    max_retries: int = 2


@dataclass
class LayerNode:
    """Represents a layer in the hierarchy."""
    name: str
    layer_type: str
    width: float
    height: float
    x: float
    y: float
    opacity: float = 100.0
    blend_mode: str = "normal"
    visible: bool = True
    is_locked: bool = False
    has_effects: bool = False
    children: list = field(default_factory=list)
    depth: int = 0
    thumbnail: object = None  # PIL Image or path

    def to_metadata(self) -> LayerMetadata:
        return LayerMetadata(
            name=self.name,
            layer_type=self.layer_type,
            width=self.width,
            height=self.height,
            x=self.x,
            y=self.y,
            opacity=self.opacity,
            blend_mode=self.blend_mode,
            visible=self.visible,
            has_effects=self.has_effects,
            child_count=len(self.children),
        )


@dataclass
class BatchResult:
    """Result of batch processing a single layer."""
    original_name: str
    new_name: str
    confidence: float
    reasoning: str
    status: str  # "renamed", "skipped", "low_confidence", "error"
    path: str = ""  # hierarchy path like "group > subgroup > layer"


@dataclass
class BatchReport:
    """Summary report of batch processing."""
    total_layers: int = 0
    renamed: int = 0
    skipped: int = 0
    low_confidence: int = 0
    errors: int = 0
    results: list = field(default_factory=list)
    low_confidence_items: list = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"Processed {self.total_layers} layers: "
            f"{self.renamed} renamed, {self.skipped} skipped, "
            f"{self.low_confidence} low confidence, {self.errors} errors"
        )


class BatchNamer:
    """Processes multiple layers with hierarchy awareness and confidence gating."""

    def __init__(self, api_key: Optional[str] = None, config: Optional[BatchConfig] = None):
        self.namer = LayerNamer(api_key=api_key)
        self.config = config or BatchConfig()
        self.scorer = ConfidenceScorer(
            high_threshold=self.config.confidence_threshold,
            low_threshold=self.config.low_confidence_threshold,
        )

    def _flatten_layers(self, nodes: list, path: str = "") -> list:
        """Flatten layer tree into a list with hierarchy paths."""
        flat = []
        for node in nodes:
            current_path = f"{path} > {node.name}" if path else node.name
            flat.append((node, current_path))
            if node.children:
                flat.extend(self._flatten_layers(node.children, current_path))
        return flat

    def _should_process(self, node: LayerNode) -> tuple[bool, str]:
        """Determine if a layer should be processed."""
        if self.config.skip_locked and node.is_locked:
            return False, "locked"
        if self.config.skip_hidden and not node.visible:
            return False, "hidden"
        if self.config.skip_groups and node.layer_type == "group":
            return False, "group"
        return True, ""

    def process_layer(self, node: LayerNode, path: str = "") -> BatchResult:
        """Process a single layer node."""
        should_process, reason = self._should_process(node)

        if not should_process:
            return BatchResult(
                original_name=node.name,
                new_name=node.name,
                confidence=0.0,
                reasoning=f"Skipped: {reason}",
                status="skipped",
                path=path,
            )

        try:
            if node.thumbnail is None:
                return BatchResult(
                    original_name=node.name,
                    new_name=node.name,
                    confidence=0.0,
                    reasoning="No thumbnail available",
                    status="error",
                    path=path,
                )

            result = self.namer.name_layer(node.thumbnail, node.to_metadata())

            report = self.scorer.score(result.confidence, result.metadata)

            if report.level == "low":
                return BatchResult(
                    original_name=node.name,
                    new_name=result.suggested_name,
                    confidence=result.confidence,
                    reasoning=result.reasoning,
                    status="low_confidence",
                    path=path,
                )

            return BatchResult(
                original_name=node.name,
                new_name=result.suggested_name,
                confidence=result.confidence,
                reasoning=result.reasoning,
                status="renamed",
                path=path,
            )

        except Exception as e:
            return BatchResult(
                original_name=node.name,
                new_name=node.name,
                confidence=0.0,
                reasoning=f"Error: {str(e)}",
                status="error",
                path=path,
            )

    def process_layers(self, layers: list) -> BatchReport:
        """Process a list of layer nodes, respecting hierarchy."""
        report = BatchReport()
        flat_layers = self._flatten_layers(layers)
        report.total_layers = len(flat_layers)

        for node, path in flat_layers:
            result = self.process_layer(node, path)
            report.results.append(result)

            if result.status == "renamed":
                report.renamed += 1
            elif result.status == "skipped":
                report.skipped += 1
            elif result.status == "low_confidence":
                report.low_confidence += 1
                report.low_confidence_items.append(result)
            elif result.status == "error":
                report.errors += 1

        return report

    def process_flat_list(self, layer_data: list[dict]) -> BatchReport:
        """Process layers from a flat list of dicts (no hierarchy).

        Each dict should have: name, layer_type, width, height, x, y,
        and optionally: thumbnail (path/PIL Image), opacity, blend_mode, visible, is_locked
        """
        report = BatchReport()
        report.total_layers = len(layer_data)

        for data in layer_data:
            thumbnail = data.pop("thumbnail", None)
            metadata = LayerMetadata(**{k: v for k, v in data.items() if hasattr(LayerMetadata, k)})

            node = LayerNode(
                name=metadata.name,
                layer_type=metadata.layer_type,
                width=metadata.width,
                height=metadata.height,
                x=metadata.x,
                y=metadata.y,
                opacity=metadata.opacity,
                blend_mode=metadata.blend_mode,
                visible=metadata.visible,
                is_locked=metadata.is_locked,
                has_effects=metadata.has_effects,
                thumbnail=thumbnail,
            )

            result = self.process_layer(node, metadata.name)
            report.results.append(result)

            if result.status == "renamed":
                report.renamed += 1
            elif result.status == "skipped":
                report.skipped += 1
            elif result.status == "low_confidence":
                report.low_confidence += 1
                report.low_confidence_items.append(result)
            elif result.status == "error":
                report.errors += 1

        return report

    def export_results(self, report: BatchReport, output_path: str):
        """Export batch results to JSON."""
        data = {
            "summary": {
                "total": report.total_layers,
                "renamed": report.renamed,
                "skipped": report.skipped,
                "low_confidence": report.low_confidence,
                "errors": report.errors,
            },
            "results": [
                {
                    "original": r.original_name,
                    "new": r.new_name,
                    "confidence": r.confidence,
                    "reasoning": r.reasoning,
                    "status": r.status,
                    "path": r.path,
                }
                for r in report.results
            ],
            "low_confidence_items": [
                {
                    "original": r.original_name,
                    "suggested": r.new_name,
                    "confidence": r.confidence,
                    "reasoning": r.reasoning,
                }
                for r in report.low_confidence_items
            ],
        }

        with open(output_path, "w") as f:
            json.dump(data, f, indent=2)


def get_recommended_name(report: BatchReport, threshold: float = 0.7) -> dict[str, str]:
    """Build a rename map from confident results only."""
    rename_map = {}
    for result in report.results:
        if result.status == "renamed" and result.confidence >= threshold:
            rename_map[result.original_name] = result.new_name
    return rename_map
