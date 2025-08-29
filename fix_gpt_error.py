#!/usr/bin/env python3
"""
Fix for the GPT fallback error in the notebook
"""

import base64, json, pathlib, os
from pdf2image import convert_from_path
from openai import OpenAI

# Check if API key is set
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    print("❌ OPENAI_API_KEY environment variable not set!")
    print("Please set it with: export OPENAI_API_KEY='your-key-here'")
    exit(1)

client = OpenAI(api_key=api_key)

def _img_b64(p):
    with open(p, "rb") as f:
        return base64.b64encode(f.read()).decode()

def pdf_first_page_to_png(pdf_path, out_dir="output"):
    out = pathlib.Path(out_dir); out.mkdir(exist_ok=True, parents=True)
    pages = convert_from_path(str(pdf_path), dpi=300)
    img_path = out / (pathlib.Path(pdf_path).stem + "_p1.png")
    pages[0].save(img_path, "PNG")
    return str(img_path)

def gpt_fallback_quantities(image_path, wanted_keys):
    """Return dict keyed by schema items from a page image."""
    # Filter out any None keys
    valid_keys = [k for k in wanted_keys if k is not None]
    if not valid_keys:
        print("⚠️  No valid keys provided for GPT analysis")
        return {}
    
    prompt = (
        "You are a takeoff analyst. Return JSON array of items with:\n"
        "- item_type (one of: " + ", ".join(valid_keys) + ")\n"
        "- quantity (number)\n- unit (SF or LF)\n"
        "- how_measured\n- confidence (0-100)\n"
        "Return only JSON."
    )
    
    try:
        b64 = _img_b64(image_path)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role":"system","content":"Extract hardscape quantities from the image."},
                {"role":"user","content":[
                    {"type":"text","text": prompt},
                    {"type":"image_url","image_url":{"url": f"data:image/png;base64,{b64}"}}
                ]}
            ],
            max_tokens=1200
        )
        
        data = json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"❌ Error in GPT API call: {e}")
        data = []

    # fold into schema shape - only use valid keys
    out = {k: {"quantity": 0.0, "unit": None, "how_measured": "gpt_fallback", "confidence": 70, "sources": []}
           for k in valid_keys}
    
    for row in data:
        k = row.get("item_type")
        if k in out and row.get("quantity") is not None:
            try:
                q = float(row["quantity"])
                out[k]["quantity"] += q
                out[k]["unit"] = out[k]["unit"] or row.get("unit")
                out[k]["how_measured"] = row.get("how_measured","gpt_fallback")
                out[k]["confidence"] = max(out[k]["confidence"], row.get("confidence",70))
            except:
                pass
    return out

# Test the fix
if __name__ == "__main__":
    print("🔧 Testing GPT fallback fix...")
    
    # Load your normalized data
    try:
        with open("data/normalized/24-069_normalized.json", "r") as f:
            normalized = json.load(f)["items"]
        print(f"✅ Loaded normalized data with {len(normalized)} items")
        
        # Debug: show what's in the normalized data
        print(f"\n🔍 Debug - Normalized data structure:")
        for k, v in normalized.items():
            print(f"  {k}: {v}")
        
        # Get keys with quantities > 0, filtering out None keys and None quantities
        wanted_keys = []
        for k, v in normalized.items():
            if k is not None and v is not None and "quantity" in v:
                qty = v["quantity"]
                if qty is not None and qty > 0:
                    wanted_keys.append(k)
        
        print(f"\n📊 Valid keys for GPT analysis: {wanted_keys}")
        
        if wanted_keys:
            # Convert PDF to image
            pdf_path = "Landscape 7-2-25 R5.0.pdf"
            if os.path.exists(pdf_path):
                img_path = pdf_first_page_to_png(pdf_path)
                print(f"🖼️  Converted PDF to: {img_path}")
                
                # Run GPT analysis
                gpt_results = gpt_fallback_quantities(img_path, wanted_keys)
                print("✅ GPT fallback completed successfully!")
                
                # Show results
                print(f"\n📊 GPT Analysis Results:")
                print(f"="*50)
                for key, data in gpt_results.items():
                    if data["quantity"] > 0:
                        print(f"{key}: {data['quantity']} {data['unit']} (confidence: {data['confidence']}%)")
            else:
                print(f"❌ PDF file not found: {pdf_path}")
        else:
            print("⚠️  No valid keys found for GPT analysis")
            
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
