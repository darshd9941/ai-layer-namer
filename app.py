"""Streamlit web app for uploading PSD screenshots and getting layer names."""

import os
import json
import streamlit as st
from PIL import Image
from pathlib import Path

from namer import LayerNamer, LayerMetadata, NamerResult
from confidence import ConfidenceScorer, ConfidenceReport
from batch_namer import BatchNamer, BatchConfig, BatchResult


st.set_page_config(
    page_title="AI Layer Namer",
    page_icon="🎨",
    layout="wide",
)

st.title("🎨 AI Layer Namer")
st.caption("Analyze Photoshop layer thumbnails and get semantic names powered by Claude Vision")


def init_namer():
    api_key = os.environ.get("ANTHROPIC_API_KEY") or st.session_state.get("api_key")
    if not api_key:
        st.error("Please provide your Anthropic API key in the sidebar or set ANTHROPIC_API_KEY in your environment.")
        st.stop()
    return LayerNamer(api_key=api_key)


with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("Anthropic API Key", type="password", help="Your Claude API key")
    if api_key:
        st.session_state["api_key"] = api_key

    st.divider()
    confidence_threshold = st.slider(
        "Confidence Threshold",
        min_value=0.0,
        max_value=1.0,
        value=0.7,
        step=0.05,
        help="Minimum confidence to auto-rename. Below this requires manual review.",
    )

    st.divider()
    st.markdown("### Confidence Levels")
    st.markdown(
        f"- **High** (≥ {confidence_threshold}): Auto-rename ready\n"
        f"- **Medium** (≥ 0.4): Review suggested\n"
        f"- **Low** (< 0.4): Manual review required"
    )

tab_single, tab_batch = st.tabs(["Single Layer", "Batch Process"])

with tab_single:
    st.subheader("Analyze a Single Layer")

    uploaded_file = st.file_uploader(
        "Upload layer thumbnail",
        type=["png", "jpg", "jpeg", "webp"],
        help="Upload a screenshot or export of the layer",
    )

    col1, col2 = st.columns(2)

    with col1:
        layer_name = st.text_input("Current layer name", value="unnamed", key="single_name")
        layer_type = st.selectbox(
            "Layer type",
            ["pixel", "text", "shape", "group", "adjustment", "smart_object"],
            key="single_type",
        )

    with col2:
        layer_width = st.number_input("Width (px)", value=0.0, min_value=0.0, key="single_w")
        layer_height = st.number_input("Height (px)", value=0.0, min_value=0.0, key="single_h")

    if uploaded_file:
        image = Image.open(uploaded_file)
        st.image(image, caption="Uploaded layer thumbnail", use_container_width=True)

    if st.button("Analyze Layer", type="primary", use_container_width=True):
        if uploaded_file:
            namer = init_namer()
            with st.spinner("Analyzing with Claude Vision..."):
                result = namer.name_layer_from_file(
                    image_path=uploaded_file,
                    layer_name=layer_name,
                    layer_type=layer_type,
                    width=layer_width,
                    height=layer_height,
                    x=0,
                    y=0,
                )

            scorer = ConfidenceScorer(
                high_threshold=confidence_threshold,
                low_threshold=0.4,
            )
            report = scorer.score(result.confidence, result.metadata)

            st.divider()

            col_a, col_b = st.columns([2, 1])

            with col_a:
                st.markdown("### Suggested Name")
                st.code(result.suggested_name, language=None)

            with col_b:
                st.markdown("### Confidence")
                color_map = {"high": "green", "medium": "orange", "low": "red"}
                st.markdown(
                    f":{color_map[report.level]}[{report.level.upper()} — {result.confidence:.0%}]"
                )

            st.markdown("**Reasoning:**", result.reasoning)
        else:
            st.warning("Please upload an image first.")

with tab_batch:
    st.subheader("Batch Process Multiple Layers")

    st.markdown(
        "Upload multiple layer thumbnails and configure naming rules. "
        "Results are grouped by confidence level for easy review."
    )

    batch_files = st.file_uploader(
        "Upload layer thumbnails",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="batch_upload",
    )

    if batch_files:
        st.write(f"**{len(batch_files)} files uploaded**")

        cols = st.columns(min(len(batch_files), 4))
        for i, f in enumerate(batch_files[:8]):
            img = Image.open(f)
            with cols[i % min(len(batch_files), 4)]:
                st.image(img, caption=f.name, use_container_width=True)

        if len(batch_files) > 8:
            st.info(f"...and {len(batch_files) - 8} more files")

    skip_locked = st.checkbox("Skip locked layers", value=True, key="batch_locked")
    skip_hidden = st.checkbox("Skip hidden layers", value=False, key="batch_hidden")

    if st.button("Process Batch", type="primary", use_container_width=True):
        if batch_files:
            namer = init_namer()

            layer_data = []
            for f in batch_files:
                img = Image.open(f)
                name = Path(f.name).stem
                layer_data.append({
                    "name": name,
                    "layer_type": "pixel",
                    "width": float(img.width),
                    "height": float(img.height),
                    "x": 0.0,
                    "y": 0.0,
                    "thumbnail": img,
                })

            config = BatchConfig(
                confidence_threshold=confidence_threshold,
                low_confidence_threshold=0.4,
                skip_locked=skip_locked,
                skip_hidden=skip_hidden,
            )

            batch_namer = BatchNamer(config=config)

            with st.spinner(f"Processing {len(layer_data)} layers..."):
                report = batch_namer.process_layers(
                    [batch_namer.process_layer.__func__.__self__._make_node(d) for d in layer_data]
                )

            st.divider()
            st.markdown(f"### Results: {report.summary()}")

            if report.renamed > 0:
                st.markdown("#### High Confidence (Auto-rename)")
                for r in report.results:
                    if r.status == "renamed":
                        col1, col2, col3 = st.columns([2, 2, 1])
                        with col1:
                            st.text(r.original_name)
                        with col2:
                            st.code(r.new_name, language=None)
                        with col3:
                            st.caption(f"{r.confidence:.0%}")

            if report.low_confidence_items:
                st.markdown("#### Low Confidence (Manual Review)")
                for r in report.low_confidence_items:
                    with st.expander(f"⚠️ {r.original_name} → {r.new_name} ({r.confidence:.0%})"):
                        st.write(f"**Reasoning:** {r.reasoning}")
                        new_name = st.text_input(
                            "Override name",
                            value=r.new_name,
                            key=f"override_{r.original_name}",
                        )

            batch_export = report
            export_data = {
                "summary": {
                    "total": batch_export.total_layers,
                    "renamed": batch_export.renamed,
                    "skipped": batch_export.skipped,
                    "low_confidence": batch_export.low_confidence,
                },
                "results": [
                    {"original": r.original_name, "new": r.new_name, "confidence": r.confidence}
                    for r in batch_export.results
                ],
            }

            st.download_button(
                "Download Results JSON",
                data=json.dumps(export_data, indent=2),
                file_name="layer-naming-results.json",
                mime="application/json",
            )
        else:
            st.warning("Please upload files first.")


st.divider()
st.caption("Powered by Claude Vision API · Built with Streamlit")
