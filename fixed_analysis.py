#!/usr/bin/env python3
"""
Fixed version of the hardscape analysis code
"""

import json, re, pathlib
from collections import defaultdict
import yaml

# --- paths ---
RAW_DIR = pathlib.Path("data/parsed_tables")
OUT_DIR = pathlib.Path("data/normalized")
RULEPACK_DIR = pathlib.Path("rulepacks")

# Ensure directories exist
OUT_DIR.mkdir(parents=True, exist_ok=True)

print(f"📁 RAW_DIR: {RAW_DIR}")
print(f"📁 OUT_DIR: {OUT_DIR}")
print(f"📁 RULEPACK_DIR: {RULEPACK_DIR}")

# --- load universal taxonomy & alias patterns ---
try:
    taxonomy_file = RULEPACK_DIR / "universal_taxonomy.json"
    print(f"📄 Loading taxonomy from: {taxonomy_file}")
    taxonomy = json.loads(taxonomy_file.read_text())["items"]
    print(f"✅ Loaded {len(taxonomy)} taxonomy items")
except Exception as e:
    print(f"❌ Error loading taxonomy: {e}")
    exit(1)

try:
    aliases_file = RULEPACK_DIR / "aliases_default.yaml"
    print(f"📄 Loading aliases from: {aliases_file}")
    aliases = yaml.safe_load(aliases_file.read_text())["aliases"]
    alias_patterns = {k: [re.compile(p, re.IGNORECASE) for p in v] for k, v in aliases.items()}
    print(f"✅ Loaded {len(aliases)} alias categories")
except Exception as e:
    print(f"❌ Error loading aliases: {e}")
    exit(1)

# --- helpers ---
def clean_num(x):
    if x is None: return None
    s = str(x).strip()
    s = re.sub(r"[^\d\.x\-]", "", s)  # keep digits, dot, x for dims like 8x8
    if "x" in s:                      # 8x8 goes to string
        return s
    try:
        if s == "": return None
        return float(s)
    except:
        return None

def guess_unit(desc, unit_cell):
    # prefer explicit unit cell; fallback from description tokens
    unit = (str(unit_cell).strip().upper() if unit_cell else "")
    if unit in {"SF","LF","EA"}: return unit
    if re.search(r"\bSF\b|\bsq\.? ?ft", str(desc), re.I): return "SF"
    if re.search(r"\bLF\b|\blin\.? ?ft", str(desc), re.I): return "LF"
    if re.search(r"\bEA\b|\bcount\b|\beach\b", str(desc), re.I): return "EA"
    return None

def classify(description):
    desc = str(description).lower()
    for key, patterns in alias_patterns.items():
        if any(p.search(desc) for p in patterns):
            return key
    return None  # unknown row

def normalize_table_rows(tables, sheet_ref=""):
    """
    tables = list of tables (each: list of rows), as produced by pdfplumber.extract_tables()
    returns dict keyed by taxonomy with quantity + provenance list
    """
    agg = {
        key: {
            "quantity": 0 if key != "Spa_Dimensions" else None,
            "unit": None,
            "provenance": []
        }
        for key in taxonomy
    }

    for tbl in tables:
        if not tbl or len(tbl) < 2:  # Skip empty tables
            continue
            
        # heuristically detect header indexes
        header = [c.strip().lower() if c else "" for c in tbl[0]]
        # try to pick columns by common header names
        try:
            idx_desc = max((i for i,h in enumerate(header) if "desc" in h or "material" in h), default=0)
            idx_qty  = max((i for i,h in enumerate(header) if "qty" in h or "quantity" in h or "total" in h), default=1)
            idx_unit = max((i for i,h in enumerate(header) if "unit" in h), default=None)
        except Exception:
            idx_desc, idx_qty, idx_unit = 0, 1, None

        for r in tbl[1:]:
            if not any(r): 
                continue
            desc = r[idx_desc] if idx_desc is not None and idx_desc < len(r) else ""
            qty_cell = r[idx_qty] if idx_qty is not None and idx_qty < len(r) else ""
            unit_cell = r[idx_unit] if idx_unit is not None and idx_unit < len(r) else ""

            key = classify(desc)
            if not key:
                continue  # not a hardscape row we care about

            # quantity: allow "8x8" for Spa_Dimensions; else numeric
            qty_val = clean_num(qty_cell)
            unit = guess_unit(desc, unit_cell)

            prov = {
                "how_measured": "from table row",
                "sheet_reference": sheet_ref,
                "source_row": {"desc": desc, "qty": qty_cell, "unit": unit_cell}
            }

            if key == "Spa_Dimensions":
                if isinstance(qty_val, str) and "x" in qty_val:
                    agg[key]["quantity"] = qty_val
                    agg[key]["unit"] = None
                    agg[key]["provenance"].append(prov)
            else:
                if isinstance(qty_val, (int,float)):
                    agg[key]["quantity"] += qty_val
                    agg[key]["unit"] = unit or agg[key]["unit"] or "EA"  # fallback
                    agg[key]["provenance"].append(prov)

    return agg

# --- load your parsed tables and normalize ---
try:
    # pick the file that contains the hardscape schedule (you mentioned page_2)
    tables_file = RAW_DIR / "page_2_tables.json"
    print(f"📄 Loading tables from: {tables_file}")
    
    if not tables_file.exists():
        print(f"❌ Tables file not found: {tables_file}")
        print(f"Available files in {RAW_DIR}: {list(RAW_DIR.glob('*.json'))}")
        exit(1)
    
    tables_p2 = json.loads(tables_file.read_text())
    print(f"✅ Loaded tables data")

    # pdfplumber gives tables as lists of rows; if your JSON is already in that shape,
    # pass it straight in; if it's wrapped, adjust here:
    tables = tables_p2  # adjust if your structure differs

    normalized = normalize_table_rows(tables, sheet_ref="24-069")

    # ensure all taxonomy keys exist; coerce blanks
    for k,v in normalized.items():
        if k != "Spa_Dimensions" and (v["quantity"] is None):
            v["quantity"] = 0
        if k != "Spa_Dimensions" and v["unit"] is None:
            v["unit"] = "UNKNOWN"

    # write out
    out_path = OUT_DIR / "24-069_normalized.json"
    out_path.write_text(json.dumps({
        "schema_version": "1.0",
        "sheet_reference": "24-069",
        "items": normalized
    }, indent=2))
    print(f"✅ Normalized data saved → {out_path}")
    
    # Show summary
    print(f"\n📊 Analysis Summary:")
    print(f"="*50)
    for key, data in normalized.items():
        if data["quantity"] and data["quantity"] > 0:
            print(f"{key}: {data['quantity']} {data['unit']}")
    
except Exception as e:
    print(f"❌ Error processing tables: {e}")
    import traceback
    traceback.print_exc()
