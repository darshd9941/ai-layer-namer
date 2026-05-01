"""Core engine: analyzes Photoshop layer thumbnails via Claude Vision API and returns semantic names."""

import os
import base64
import anthropic
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
from PIL import Image
import io


@dataclass
class LayerMetadata:
    """Metadata about a Photoshop layer."""
    name: str
    layer_type: str  # pixel, text, shape, group, adjustment, smart_object
    width: float
    height: float
    x: float
    y: float
    opacity: float = 100.0
    blend_mode: str = "normal"
    visible: bool = True
    parent_group: Optional[str] = None
    child_count: int = 0
    has_effects: bool = False
    is_locked: bool = False


@dataclass
class NamerResult:
    """Result from the layer namer."""
    suggested_name: str
    confidence: float
    reasoning: str
    original_name: str
    metadata: Optional[LayerMetadata] = None


class LayerNamer:
    """Analyzes layer thumbnails using Claude Vision API to generate semantic names."""

    MODEL = "claude-sonnet-4-20250514"

    SYSTEM_PROMPT = """You are an expert Photoshop layer naming assistant. You analyze layer thumbnails and metadata to suggest clear, semantic names.

Naming conventions to follow:
- Use kebab-case: "hero-shadow", "bg-gradient-blue", "cta-button"
- Be specific: "icon-settings-gear" not just "icon"
- Group prefixes: "group-header", "group-footer"
- Backgrounds: "bg-gradient-blue", "bg-pattern-dots"
- Text: "title-hero", "body-description", "label-price"
- Buttons: "cta-primary", "btn-submit", "link-nav-about"
- Images: "img-hero-banner", "avatar-user-profile"
- Shapes: "divider-line", "circle-decoration"
- Shadows: "shadow-card-elevation"
- Effects: "glow-accent-green", "overlay-dark"

Return ONLY a JSON object with these exact keys:
{
  "name": "the-suggested-name",
  "confidence": 0.0 to 1.0,
  "reasoning": "brief explanation of why this name"
}"""

    def __init__(self, api_key: Optional[str] = None):
        self.client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))

    def _image_to_base64(self, image: Image.Image) -> str:
        buffered = io.BytesIO()
        image.save(buffered, format="PNG")
        return base64.standard_b64encode(buffered.getvalue()).decode("utf-8")

    def _load_image(self, image_input) -> str:
        """Load an image from file path, PIL Image, or bytes and return base64."""
        if isinstance(image_input, Image.Image):
            return self._image_to_base64(image_input)
        elif isinstance(image_input, (bytes, bytearray)):
            img = Image.open(io.BytesIO(image_input))
            return self._image_to_base64(img)
        elif isinstance(image_input, (str, Path)):
            img = Image.open(image_input)
            return self._image_to_base64(img)
        else:
            raise ValueError(f"Unsupported image input type: {type(image_input)}")

    def name_layer(self, thumbnail, metadata: LayerMetadata) -> NamerResult:
        """Analyze a layer thumbnail and return a semantic name."""
        import json

        b64_image = self._load_image(thumbnail)

        metadata_text = f"""Layer Metadata:
- Current name: {metadata.name}
- Type: {metadata.layer_type}
- Dimensions: {metadata.width}x{metadata.height}
- Position: ({metadata.x}, {metadata.y})
- Opacity: {metadata.opacity}%
- Blend mode: {metadata.blend_mode}
- Visible: {metadata.visible}
- Parent group: {metadata.parent_group or 'none'}
- Child layers: {metadata.child_count}
- Has layer effects: {metadata.has_effects}"""

        response = self.client.messages.create(
            model=self.MODEL,
            max_tokens=256,
            system=self.SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": b64_image,
                            },
                        },
                        {
                            "type": "text",
                            "text": f"Analyze this Photoshop layer and suggest a semantic name.\n\n{metadata_text}",
                        },
                    ],
                }
            ],
        )

        result_text = response.content[0].text.strip()
        result = json.loads(result_text)

        return NamerResult(
            suggested_name=result["name"],
            confidence=result["confidence"],
            reasoning=result["reasoning"],
            original_name=metadata.name,
            metadata=metadata,
        )

    def name_layer_from_file(
        self,
        image_path: str,
        layer_name: str = "unnamed",
        layer_type: str = "pixel",
        width: float = 0,
        height: float = 0,
        x: float = 0,
        y: float = 0,
        **kwargs,
    ) -> NamerResult:
        """Convenience method: name a layer from a file path and flat metadata."""
        metadata = LayerMetadata(
            name=layer_name,
            layer_type=layer_type,
            width=width,
            height=height,
            x=x,
            y=y,
            **kwargs,
        )
        return self.name_layer(image_path, metadata)
