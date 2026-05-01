# AI Layer Namer

> Analyze Photoshop layers visually → rename with semantic names using Claude Vision.

## Problem

Designers and developers working with PSD files face messy layer names like `Layer 1`, `Layer 2`, `Group 4 copy 3`. Renaming hundreds of layers manually is tedious, error-prone, and kills productivity. Existing tools rely on heuristics that miss visual context.

## Solution

AI Layer Namer uses **Claude's vision API** to actually *look* at each layer thumbnail, understands what it is (a button, a shadow, a gradient), and generates a clear semantic name like `hero-shadow`, `bg-gradient-blue`, or `cta-button`.

### Features

- **Visual Analysis** — Sends layer thumbnails to Claude Vision for context-aware naming
- **Metadata-Aware** — Uses layer type, position, size, opacity, blend mode, and hierarchy
- **Confidence Scoring** — Every name comes with a confidence score; low-confidence items flagged for manual review
- **Batch Processing** — Process entire PSD layer trees with hierarchy awareness
- **Web App** — Streamlit UI for uploading screenshots and getting instant names
- **Export** — Download results as JSON for integration into your workflow

## Installation

```bash
git clone https://github.com/darshd9941/ai-layer-namer.git
cd ai-layer-namer
pip install -r requirements.txt
```

## Configuration

```bash
cp .env.example .env
# Edit .env and add your Anthropic API key
```

Or set the environment variable directly:

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Usage

### Web App

```bash
streamlit run app.py
```

Upload layer thumbnails (PNG/JPG exports from Photoshop) and get instant semantic name suggestions.

### Python API

```python
from namer import LayerNamer, LayerMetadata

namer = LayerNamer()  # Uses ANTHROPIC_API_KEY from env

result = namer.name_layer_from_file(
    image_path="layer-screenshot.png",
    layer_name="Layer 1",
    layer_type="shape",
    width=200,
    height=50,
    x=100,
    y=300,
)

print(result.suggested_name)   # "cta-button-primary"
print(result.confidence)       # 0.92
print(result.reasoning)        # "Rounded rectangle shape consistent with a CTA button..."
```

### Batch Processing

```python
from batch_namer import BatchNamer, BatchConfig

config = BatchConfig(
    confidence_threshold=0.7,   # Auto-rename if above this
    low_confidence_threshold=0.4,
    skip_locked=True,
)

namer = BatchNamer(config=config)
report = namer.process_flat_list([
    {"name": "Layer 1", "layer_type": "pixel", "width": 800, "height": 600, "x": 0, "y": 0, "thumbnail": img1},
    {"name": "Layer 2", "layer_type": "text", "width": 200, "height": 30, "x": 50, "y": 20, "thumbnail": img2},
])

print(report.summary())
# "Processed 2 layers: 2 renamed, 0 skipped, 0 low confidence, 0 errors"

namer.export_results(report, "results.json")
```

## Confidence Threshold

Every suggested name includes a confidence score (0.0–1.0) based on how well the AI can identify the layer:

| Level | Range | Action |
|-------|-------|--------|
| **High** | ≥ 0.7 | Auto-rename ready. Name is reliable. |
| **Medium** | 0.4 – 0.7 | Review suggested. Verify before applying. |
| **Low** | < 0.4 | Manual naming recommended. AI is uncertain. |

Adjust the threshold in the sidebar (web app) or `BatchConfig` (API) to match your risk tolerance:

- **Lower threshold** (e.g., 0.5) — More auto-renames, but higher chance of misnaming
- **Higher threshold** (e.g., 0.8) — Safer, but more items flagged for manual review

## Architecture

```
namer.py          — Core engine (Claude Vision API calls)
batch_namer.py    — Batch processing with hierarchy + confidence gating
app.py            — Streamlit web interface
confidence.py     — Scoring and categorization
```

## License

MIT — see [LICENSE](LICENSE)
