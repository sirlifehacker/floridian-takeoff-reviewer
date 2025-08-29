# app.py  —  Streamlit review UI (simplified)
# Run:  streamlit run app.py

import json, os, io, math, shutil, base64, re
from pathlib import Path
from typing import Dict, List, Tuple, Any

import numpy as np
import pandas as pd
from PIL import Image
import streamlit as st
import yaml
import pdfplumber
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ----------------------------
# Project paths / constants
# ----------------------------
ROOT = Path(".")
PLANS_DIR = ROOT / "data" / "plans"
OUTPUT_DIR = ROOT / "output"
MEMORY_DIR = ROOT / "memory"
RULEPACKS_DIR = ROOT / "rulepacks"
ADAPTERS_DIR = RULEPACKS_DIR / "builder_adapters"
MEMORY_DIR.mkdir(parents=True, exist_ok=True)
ADAPTERS_DIR.mkdir(parents=True, exist_ok=True)

# ----------------------------
# Streamlit page config
# ----------------------------
st.set_page_config(
    page_title="Takeoff Reviewer",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Force dark mode look (works with Streamlit dark theme)
st.markdown("""
<style>
/* tighten paddings */
.main .block-container {padding-top: 1rem; padding-bottom: 1rem;}
/* thumbnails */
.thumb {border:1px solid #333; border-radius:8px;}
/* right table font */
.small {font-size: 0.9rem;}
/* table styling */
.dataframe {font-size: 0.9rem;}
.stButton > button {margin: 2px 0;}
/* custom button styling */
.custom-green-button {background-color: #28a745 !important; color: white !important; border-color: #28a745 !important;}
.custom-green-button:hover {background-color: #218838 !important; border-color: #1e7e34 !important;}
/* smaller image info text */
.image-info-text {font-size: 0.5em !important;}


</style>
""", unsafe_allow_html=True)

# ----------------------------
# Small helpers
# ----------------------------
def discover_plans() -> List[str]:
    if not PLANS_DIR.exists():
        return []
    return sorted([p.name for p in PLANS_DIR.iterdir() if p.is_dir()])

def pages_for(plan_id: str) -> List[Path]:
    folder = PLANS_DIR / plan_id
    return sorted(folder.glob("*.png"))

def load_takeoff(plan_id: str) -> Dict[str, Any]:
    p = OUTPUT_DIR / f"{plan_id}_takeoff.json"
    if p.exists():
        return json.loads(p.read_text())
    return {"plan_id": plan_id, "items": {}}

def save_takeoff(plan_id: str, data: Dict[str, Any]):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / f"{plan_id}_takeoff.json").write_text(json.dumps(data, indent=2))
    # CSV
    rows = []
    for k, v in data["items"].items():
        rows.append({
            "item_type": k,
            "quantity": v.get("quantity"),
            "unit": v.get("unit"),
            "how_measured": v.get("how_measured"),
            "confidence": v.get("confidence"),
            "sheet_reference": v.get("sheet_reference",""),
            "assumptions": v.get("assumptions",""),
            "status": v.get("status","pending"),
            "source": v.get("source","")
        })
    pd.DataFrame(rows).to_csv(OUTPUT_DIR / f"{plan_id}_takeoff.csv", index=False)

def append_training_example(plan_id: str, normalized: Dict[str, Any], source: str = "manual_review", builder: str = "unknown"):
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    p = MEMORY_DIR / "training_examples.jsonl"
    rec = {
        "plan_id": plan_id,
        "builder": builder,
        "source": source,
        "normalized": normalized
    }
    with p.open("a") as f:
        f.write(json.dumps(rec) + "\n")

def color_for_conf(c: float) -> str:
    if c is None: return "#888"
    if c < 0.70: return "#d9534f"   # red
    if c < 0.85: return "#f0ad4e"   # amber
    return "#5cb85c"               # green

def crop_thumbnail(img: Image.Image, bbox: Tuple[int,int,int,int], max_w=140) -> Image.Image:
    x,y,w,h = bbox
    x2,y2 = x+w, y+h
    x,y = max(0,x), max(0,y)
    x2,y2 = min(img.width,x2), min(img.height,y2)
    crop = img.crop((x,y,x2,y2))
    # scale down nicely
    scale = max_w / max(1, crop.width)
    nw, nh = int(crop.width*scale), int(crop.height*scale)
    return crop.resize((nw, nh), Image.LANCZOS)

def to_bbox(points: List[Tuple[float,float]]) -> Tuple[int,int,int,int]:
    xs = [p[0] for p in points]; ys = [p[1] for p in points]
    x1, y1 = int(min(xs)), int(min(ys))
    x2, y2 = int(max(xs)), int(max(ys))
    return (x1, y1, int(x2-x1), int(y2-y1))

def poly_area_sqpx(points: List[Tuple[float,float]]) -> float:
    if len(points) < 3: return 0.0
    x = np.array([p[0] for p in points] + [points[0][0]])
    y = np.array([p[1] for p in points] + [points[0][1]])
    return 0.5 * np.abs(np.dot(x[:-1], y[1:]) - np.dot(y[:-1], x[1:]))

# ----------------------------
# File Processing Pipeline
# ----------------------------
def normalize_plan_id(filename: str) -> str:
    """Convert filename to normalized plan_id (lowercase, underscores instead of spaces)"""
    return Path(filename).stem.lower().replace(' ', '_').replace('-', '_')

def save_uploaded_files(pdf_file, png_files, plan_id: str) -> Path:
    """Save uploaded PDF and PNG files to plan directory"""
    plan_dir = PLANS_DIR / plan_id
    plan_dir.mkdir(parents=True, exist_ok=True)
    
    # Save PDF
    if pdf_file:
        pdf_path = plan_dir / pdf_file.name
        with open(pdf_path, "wb") as f:
            f.write(pdf_file.getvalue())
    
    # Save PNGs
    png_paths = []
    if png_files:
        for png_file in png_files:
            png_path = plan_dir / png_file.name
            with open(png_path, "wb") as f:
                f.write(png_file.getvalue())
            png_paths.append(png_path)
    
    return plan_dir

def extract_tables_from_pdf(pdf_path: Path, out_dir: Path):
    """Extract tables using pdfplumber"""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables() or []
                out_path = out_dir / f"page_{i}_tables.json"
                with open(out_path, "w") as f:
                    json.dump(tables, f, indent=2)
    except Exception as e:
        st.error(f"Error extracting tables: {e}")

def gpt_fallback_analysis(plan_dir: Path, plan_id: str) -> Dict[str, Any]:
    """Run GPT fallback analysis on PNG images"""
    # Load universal schema
    schema_file = RULEPACKS_DIR / "universal_taxonomy.json"
    if not schema_file.exists():
        st.error("Universal taxonomy file not found")
        return {"plan_id": plan_id, "items": {}}
    
    schema_keys = json.loads(schema_file.read_text())["items"]
    
    # Get OpenAI client
    try:
        client = OpenAI()  # Uses OPENAI_API_KEY environment variable
    except Exception as e:
        st.error(f"OpenAI client error: {e}")
        return {"plan_id": plan_id, "items": {}}
    
    # Find all PNG files in the plan directory
    png_files = list(plan_dir.glob("*.png"))
    
    if not png_files:
        st.error("No PNG files found in plan directory")
        return {"plan_id": plan_id, "items": {}}
    
    st.info(f"Found {len(png_files)} PNG files for GPT analysis")
    
    # Initialize result
    result = {
        k: {"quantity": 0.0, "unit": None, "how_measured": "gpt_fallback",
             "confidence": 70, "sources": []}
        for k in schema_keys
    }
    
    # Process in chunks
    chunk_size = 4
    n_chunks = math.ceil(len(png_files) / chunk_size)
    
    for ci in range(n_chunks):
        chunk = png_files[ci*chunk_size:(ci+1)*chunk_size]
        
        prompt = (
            "Return a JSON array. Each object must have:\n"
            f"- item_type (one of: {', '.join(schema_keys)})\n"
            "- quantity (number)\n- unit (SF or LF)\n"
            "- how_measured (e.g., 'from plan label', 'estimated from scale')\n"
            "- confidence (0-100)\n"
            "Use all provided images/pages together. Return ONLY raw JSON (no prose)."
        )
        
        content = [{"type": "text", "text": prompt}]
        for p in chunk:
            with open(p, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            content.append({"type": "image_url",
                          "image_url": {"url": f"data:image/png;base64,{b64}"}})
        
        try:
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You extract hardscape takeoff quantities from multi-page plan images."},
                    {"role": "user", "content": content}
                ],
                max_tokens=1200
            )
            
            raw = resp.choices[0].message.content or ""
            try:
                data = json.loads(raw)
            except Exception:
                m = re.search(r"\[.*\]", raw, re.S)
                data = json.loads(m.group(0)) if m else []
            
            # Merge chunk results
            for row in data:
                k = row.get("item_type")
                if k in result and row.get("quantity") is not None:
                    try:
                        q = float(row["quantity"])
                        result[k]["quantity"] += q
                        result[k]["unit"] = result[k]["unit"] or row.get("unit")
                        result[k]["how_measured"] = row.get("how_measured", "gpt_fallback")
                        result[k]["confidence"] = max(result[k]["confidence"], row.get("confidence", 70))
                        result[k]["sources"].append({"pages": [p.name for p in chunk], "raw": row})
                    except:
                        pass
                        
        except Exception as e:
            st.error(f"GPT API error on chunk {ci+1}: {e}")
    
    return {"plan_id": plan_id, "items": result}

def run_full_pipeline(plan_dir: Path, plan_id: str, progress_bar) -> bool:
    """Run the complete processing pipeline"""
    try:
        # Find PDF and PNG files
        pdf_files = list(plan_dir.glob("*.pdf"))
        png_files = list(plan_dir.glob("*.png"))
        
        if not pdf_files:
            st.error("No PDF file found in plan directory")
            return False
        
        if not png_files:
            st.error("No PNG files found in plan directory")
            return False
        
        pdf_path = pdf_files[0]
        
        # Step 1: Extract tables from PDF (33%)
        progress_bar.progress(0.33, text="Extracting tables with pdfplumber...")
        tables_dir = Path("data/parsed_tables")
        extract_tables_from_pdf(pdf_path, tables_dir)
        
        # Step 2: Run GPT analysis on PNGs (66%)
        progress_bar.progress(0.66, text="Running GPT analysis on PNG images...")
        takeoff_data = gpt_fallback_analysis(plan_dir, plan_id)
        
        # Step 3: Save results (100%)
        progress_bar.progress(1.0, text="Saving results...")
        save_takeoff(plan_id, takeoff_data)
        
        return True
        
    except Exception as e:
        st.error(f"Pipeline error: {e}")
        return False

# ----------------------------
# Sidebar – Plan & settings
# ----------------------------
st.sidebar.title("🧭 Review Console")

# File uploader for new plans
st.sidebar.markdown("### 📤 Upload New Plan")

# Check if upload was completed
if st.session_state.get("upload_complete", False):
    st.sidebar.success("✅ Plan processed! Select it from the dropdown below.")
    st.session_state.upload_complete = False

# Note about API key
if not os.environ.get("OPENAI_API_KEY"):
    st.sidebar.warning("⚠️ Set OPENAI_API_KEY environment variable for GPT analysis")

# File uploaders
pdf_file = st.sidebar.file_uploader("Upload PDF Plan", type=["pdf"], help="Upload the main PDF plan file")
png_files = st.sidebar.file_uploader("Upload PNG Images", type=["png"], accept_multiple_files=True, help="Upload one or more PNG plan images")

if pdf_file is not None:
    # Generate normalized plan ID from PDF filename
    plan_id = normalize_plan_id(pdf_file.name)
    
    # Save files and get plan directory
    plan_dir = save_uploaded_files(pdf_file, png_files, plan_id)
    
    # Show confirmation
    png_count = len(png_files) if png_files else 0
    st.sidebar.success(f"Saved PDF + {png_count} PNGs to /plans/{plan_id}/")
    
    # Add download button for original PDF
    if pdf_file:
        with open(plan_dir / pdf_file.name, "rb") as f:
            st.sidebar.download_button(
                label=f"📥 Download Original PDF",
                data=f,
                file_name=pdf_file.name,
                mime="application/pdf",
                use_container_width=True
            )
    
    # Run pipeline button
    if st.sidebar.button("🚀 Process Plan", type="primary", use_container_width=True):
        if not png_files:
            st.sidebar.error("Please upload at least one PNG image")
        else:
            # Create progress bar
            progress_bar = st.sidebar.progress(0, text="Starting pipeline...")
            
            # Run the full pipeline
            success = run_full_pipeline(plan_dir, plan_id, progress_bar)
            
            if success:
                st.sidebar.success(f"✅ Plan {plan_id} processed successfully!")
                st.sidebar.info("Select the plan from the dropdown below to review results.")
                # Clear the uploader by setting session state
                st.session_state.upload_complete = True
            else:
                st.sidebar.error("❌ Pipeline failed. Check the error messages above.")
            
            # Clear progress bar
            progress_bar.empty()

st.sidebar.divider()

# Plan selection
st.sidebar.markdown("### 📋 Select Plan")
plans = discover_plans()
if not plans:
    st.sidebar.warning("Upload a PDF plan and PNG images to get started")
plan_id = st.sidebar.selectbox("Plan", plans, index=0 if plans else None)

conf_thresh = st.sidebar.slider("Confidence review threshold", 0.0, 1.0, 0.80, 0.05)

with st.sidebar.expander("Scale & measurement"):
    if "scale_pixels_per_foot" not in st.session_state:
        st.session_state.scale_pixels_per_foot = None
    st.number_input(
        "Pixels per foot (calibrated)",
        min_value=0.0, value=float(st.session_state.scale_pixels_per_foot or 0.0),
        step=0.1, key="scale_pixels_per_foot_input"
    )
    if st.button("Apply manual scale"):
        st.session_state.scale_pixels_per_foot = st.session_state.scale_pixels_per_foot_input

with st.sidebar.expander("Builder adapters"):
    builder_name = st.text_input("Builder name (optional)", value=st.session_state.get("builder_name",""))
    add_alias = st.checkbox("Add alias on save (use edited item name → canonical)", value=False)
    st.session_state.builder_name = builder_name
    st.session_state.add_alias = add_alias

# ----------------------------
# Load plan & outputs
# ----------------------------
if plan_id:
    pages = pages_for(plan_id)
    takeoff = load_takeoff(plan_id)
else:
    pages, takeoff = [], {"plan_id":"", "items":{}}

# Boot a minimal schema if empty
if "items" not in takeoff:
    takeoff["items"] = {}

# Track selection
if "sel_item" not in st.session_state:
    st.session_state.sel_item = None

# ----------------------------
# Header
# ----------------------------
left, right = st.columns([1,1])
with left:
    st.markdown(f"### Plan: `{plan_id}`")
with right:
    if st.button("💾 Save & Export (JSON/CSV)", type="primary", use_container_width=True, help="Writes corrected JSON + CSV, appends training example", key="save_export_btn"):
        save_takeoff(plan_id, takeoff)
        append_training_example(plan_id, takeoff["items"], source="manual_review", builder=st.session_state.get("builder_name","unknown"))
        st.success("Saved JSON/CSV and appended training example.")

# Apply custom styling to the save button
st.markdown("""
<style>
[data-testid="stButton"] button[kind="primary"] {
    background-color: #28a745 !important;
    color: white !important;
    border-color: #28a745 !important;
}
[data-testid="stButton"] button[kind="primary"]:hover {
    background-color: #218838 !important;
    border-color: #1e7e34 !important;
}
</style>
""", unsafe_allow_html=True)

# ----------------------------
# Tabs
# ----------------------------
tab_review, tab_recon = st.tabs(["✅ Review", "📊 Reconciliation"])

# ------------- REVIEW TAB -------------
with tab_review:
    if pages:
        # Show image count
        st.caption(f"Total images: {len(pages)}")

                # High-resolution image viewer
        st.subheader("Plan Sheet Viewer")
        st.caption("📄 View all uploaded plan images at full resolution (scrollable)")
        
        # Image quality info
        if pages:
            first_img = Image.open(pages[0])
            st.info(f"📊 Image Quality: {first_img.width} × {first_img.height} pixels • {len(pages)} total images")
        
        # Viewing options
        col1, col2 = st.columns([1, 2])
        with col1:
            view_options = ["Full Quality", "Optimized", "Thumbnail"]
            view_mode = st.selectbox(
                "View Mode",
                view_options,
                help="Full Quality: Native resolution, Optimized: Balanced, Thumbnail: Quick overview"
            )
        
        # Display all images in high quality
        with st.container():
            for i, img_path in enumerate(pages):
                try:
                    img = Image.open(img_path)
                    
                    # Choose display method based on view mode
                    if view_mode == "Full Quality":
                        # Display at full pixel resolution - no resizing
                        st.image(img, caption=f"Image {i+1}: {img_path.name}", width=None, use_container_width=False, clamp=True)
                    elif view_mode == "Optimized":
                        # Optimized for screen viewing
                        st.image(img, caption=f"Image {i+1}: {img_path.name}", width=800, clamp=True)
                    else:  # Thumbnail
                        # Smaller thumbnail view
                        st.image(img, caption=f"Image {i+1}: {img_path.name}", width=400, clamp=True)
                    
                    # Add download button for each image
                    with open(img_path, "rb") as f:
                        st.download_button(
                            label=f"📥 Download Full-Resolution {img_path.name}",
                            data=f,
                            file_name=img_path.name,
                            mime="image/png",
                            use_container_width=False
                        )
                    
                    st.divider()
                except Exception as e:
                    st.error(f"Error loading image {img_path.name}: {e}")

        st.divider()
        
        # Items table
        st.subheader("Items Review & Edit")
        st.caption("Review and edit takeoff items below")
        
        # Build dataframe for editing
        records = []
        for k, v in takeoff["items"].items():
            conf = float(v.get("confidence", 0.0) or 0.0)
            status = v.get("status","pending")
            if conf < conf_thresh or status!="approved":
                records.append({
                    "item_type": k,
                    "quantity": v.get("quantity"),
                    "unit": v.get("unit"),
                    "confidence": conf,
                    "how_measured": v.get("how_measured",""),
                    "status": status,
                    "assumptions": v.get("assumptions",""),
                    "sheet_reference": v.get("sheet_reference","")
                })
        
        if not records:
            st.success("🎉 Nothing left under the threshold — you're good here.")
        else:
            # Create editable dataframe
            df = pd.DataFrame(records)
            
            # Editable table using st.data_editor
            edited_df = st.data_editor(
                df,
                use_container_width=True,
                height=400,
                column_config={
                    "item_type": st.column_config.TextColumn("Item Type", width="medium"),
                    "quantity": st.column_config.NumberColumn("Quantity", width="small", format="%.2f"),
                    "unit": st.column_config.SelectboxColumn("Unit", width="small", options=["", "SF", "LF", "EA", "system", "units"]),
                    "confidence": st.column_config.NumberColumn("Confidence", width="medium", min_value=0.0, max_value=1.0, step=0.01, format="%.2f"),
                    "how_measured": st.column_config.TextColumn("How Measured", width="medium"),
                    "status": st.column_config.SelectboxColumn("Status", width="small", options=["pending", "approved", "flagged"]),
                    "assumptions": st.column_config.TextColumn("Notes/Assumptions", width="large"),
                    "sheet_reference": st.column_config.TextColumn("Sheet Ref", width="small")
                },
                hide_index=True,
                key="items_editor"
            )
            
            # Apply edits back to takeoff data
            if edited_df is not None and not edited_df.equals(df):
                for idx, row in edited_df.iterrows():
                    item_key = row["item_type"]
                    if item_key in takeoff["items"]:
                        takeoff["items"][item_key].update({
                            "quantity": row["quantity"],
                            "unit": row["unit"],
                            "confidence": row["confidence"],
                            "how_measured": row["how_measured"],
                            "status": row["status"],
                            "assumptions": row["assumptions"],
                            "sheet_reference": row["sheet_reference"]
                        })
                
                # Auto-save on edit
                save_takeoff(plan_id, takeoff)
                st.success("✅ Changes auto-saved!")
            
            st.divider()
            
            # Add new item
            st.markdown("##### Add New Item")
            col1, col2, col3 = st.columns(3)
            with col1:
                new_item_type = st.text_input("Item Type", key="new_item_type")
            with col2:
                new_item_unit = st.selectbox("Unit", ["", "SF", "LF", "EA", "system", "units"], key="new_item_unit")
            with col3:
                new_item_conf = st.slider("Confidence", 0.0, 1.0, 0.8, 0.01, key="new_item_conf")
            
            new_item_qty = st.number_input("Quantity", min_value=0.0, value=0.0, step=0.1, key="new_item_qty")
            new_item_notes = st.text_area("Notes/Assumptions", key="new_item_notes")
            
            if st.button("➕ Add New Item", type="primary", use_container_width=True):
                if new_item_type and new_item_type.strip():
                    # Create new item
                    new_item = {
                        "quantity": new_item_qty,
                        "unit": new_item_unit,
                        "confidence": new_item_conf,
                        "how_measured": "manual_review",
                        "status": "pending",
                        "assumptions": new_item_notes,
                        "sheet_reference": f"{plan_id}",
                        "source": "manual_review"
                    }
                    
                    takeoff["items"][new_item_type] = new_item
                    save_takeoff(plan_id, takeoff)
                    
                    # Clear form
                    st.session_state.new_item_type = ""
                    st.session_state.new_item_qty = 0.0
                    st.session_state.new_item_unit = ""
                    st.session_state.new_item_conf = 0.8
                    st.session_state.new_item_notes = ""
                    
                    st.success(f"✅ Added new item: {new_item_type}")
                    st.experimental_rerun()
                else:
                    st.warning("Please enter an item type")

    else:
        st.info("No pages found for this plan.")

# ------------- RECONCILIATION TAB -------------
with tab_recon:
    st.markdown("##### Computed vs. Noted (if available)")
    st.caption("If your parsed tables captured a 'noted' value, it will show here. Accept noted or keep computed.")
    # Expect optional structure: items[k]["noted"] = {"quantity": ..., "unit": ...}
    rows = []
    for k, v in takeoff["items"].items():
        comp_q = v.get("quantity"); comp_u = v.get("unit")
        noted = v.get("noted", {})
        noted_q = noted.get("quantity"); noted_u = noted.get("unit")
        delta = None
        if comp_q and noted_q:
            try:
                delta = (float(comp_q) - float(noted_q)) / max(1e-6, float(noted_q))
            except Exception:
                delta = None
        rows.append({
            "item_type": k,
            "computed_q": comp_q, "computed_u": comp_u,
            "noted_q": noted_q, "noted_u": noted_u,
            "delta_%": None if delta is None else round(delta*100.0, 2)
        })
    df_recon = pd.DataFrame(rows)
    if df_recon.empty:
        st.info("No noted values found in the JSON.")
    else:
        st.dataframe(df_recon, use_container_width=True, height=420)
        pick = st.selectbox("Pick item to reconcile", [""] + df_recon["item_type"].tolist())
        if pick:
            v = takeoff["items"].get(pick, {})
            noted = v.get("noted", {})
            cA, cB = st.columns([1,1])
            with cA:
                st.write(f"Computed: **{v.get('quantity')} {v.get('unit','')}**")
            with cB:
                st.write(f"Noted: **{noted.get('quantity')} {noted.get('unit','')}**")
            b1, b2 = st.columns([1,1])
            with b1:
                if st.button("↩️ Keep computed"):
                    v["how_measured"] = v.get("how_measured","computed_vs_noted")
                    takeoff["items"][pick] = v
                    save_takeoff(plan_id, takeoff)
                    st.success("Kept computed.")
            with b2:
                if st.button("✅ Accept noted"):
                    v["quantity"] = noted.get("quantity", v.get("quantity"))
                    v["unit"] = noted.get("unit", v.get("unit"))
                    v["how_measured"] = "accepted_noted"
                    v["confidence"] = max( v.get("confidence",0.7), 0.95)
                    v["status"] = "approved"
                    takeoff["items"][pick] = v
                    save_takeoff(plan_id, takeoff)
                    st.success("Noted values accepted and saved.")

# ------------- Footer -------------
st.markdown("---")
c1, c2, c3 = st.columns([1,1,1])
with c1:
    if st.button("🔄 Refresh"):
        st.experimental_rerun()
with c2:
    if st.button("💾 Save now"):
        save_takeoff(plan_id, takeoff)
        st.success("Saved.")
with c3:
    st.caption("Tip: Edit directly in the table above.")
