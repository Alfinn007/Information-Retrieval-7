"""Loader CSV eksternal (Kaggle / Open Icecat / dataset modern) ke skema agregator."""
from pathlib import Path
import re
from typing import Any, Dict, List
import pandas as pd

from dataset_aggregator.normalizer import _clean_invisible

EURO_TO_IDR = 17_000
USD_TO_IDR = 16_000
INR_TO_IDR = 190


def _pick(row: pd.Series, *candidates: str) -> str:
    lower_map = {str(c).strip().lower(): c for c in row.index}
    for cand in candidates:
        col = lower_map.get(cand.lower())
        if col is not None:
            val = row[col]
            if pd.notna(val) and str(val).strip() != "":
                return _clean_invisible(val).strip()
    return ""


def _parse_numeric_price(raw: str) -> float:
    s = _clean_invisible(raw).strip()
    # Tangani angka ribuan bertitik/koma Eropa vs koma ribuan US/India ("₹1,02,990", "$1,234.56")
    cleaned = re.sub(r"[^\d.]", "", s)
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _parse_price(row: pd.Series) -> int:
    for col_names, mult in (
        (("price_idr", "harga_idr", "harga"), 1.0),
        (("price_usd", "usd", "price($)"), USD_TO_IDR),
        (("price_euros", "price_eur", "eur", "final price", "price (euros)"), EURO_TO_IDR),
        (("price_inr", "inr"), INR_TO_IDR),
    ):
        raw = _pick(row, *col_names)
        if raw:
            val = _parse_numeric_price(raw)
            if val > 0:
                return int(round(val * mult))

    raw_generic = _pick(row, "price")
    if raw_generic:
        val = _parse_numeric_price(raw_generic)
        if val > 0:
            low = raw_generic.lower()
            if "$" in raw_generic or "usd" in low:
                return int(round(val * USD_TO_IDR))
            if "₹" in raw_generic or "inr" in low:
                return int(round(val * INR_TO_IDR))
            if "€" in raw_generic or "eur" in low:
                return int(round(val * EURO_TO_IDR))
            return int(round(val))
    return 0


def load_external_csvs(external_dir: Path) -> List[Dict[str, Any]]:
    """Muat seluruh file CSV di dataset_aggregator/external/ sebagai lapisan referensi."""
    ext_path = Path(external_dir)
    if not ext_path.exists():
        return []

    items: List[Dict[str, Any]] = []
    for csv_file in sorted(ext_path.glob("*.csv")):
        try:
            df = pd.read_csv(csv_file, encoding="utf-8")
        except UnicodeDecodeError:
            df = pd.read_csv(csv_file, encoding="latin1")
        if df.empty:
            continue

        source_name = f"external:{csv_file.name}"
        for _, row in df.iterrows():
            brand = _pick(row, "brand", "company", "manufacturer")
            name = _pick(row, "name", "product", "model", "title")
            if not name:
                continue
            raw_name = f"{brand} {name}".strip() if brand and not name.lower().startswith(brand.lower()) else name

            cpu = _pick(row, "cpu", "processor", "cpu_model")
            ram = _pick(row, "ram", "ram_gb", "memory_ram")
            if ram and ram.isdigit():
                ram = f"{ram}GB"
            storage = _pick(row, "storage", "memory", "ssd", "disk")
            gpu = _pick(row, "gpu", "graphics", "vga")
            inches = _pick(row, "inches", "screen_size")
            res = _pick(row, "screenresolution", "resolution", "display")
            if inches and res and not res.lower().startswith(inches.lower()):
                display = f"{inches} inch {res}"
            elif inches and not res:
                display = f"{inches} inch"
            else:
                display = res
            os_name = _pick(row, "os", "opsys", "operating_system")
            weight = _pick(row, "weight", "weight_kg")
            if weight and weight.replace(".", "", 1).isdigit():
                weight = f"{weight}kg"
            category = _pick(row, "category", "typename", "type")
            price_idr = _parse_price(row)

            desc_parts = [cpu, ram, storage, gpu, display, os_name]
            items.append({
                "source": source_name,
                "price_source": "estimasi_katalog",
                "url": _pick(row, "url", "link"),
                "raw_name": raw_name,
                "raw_description": ", ".join(p for p in desc_parts if p),
                "price_idr": price_idr,
                "brand_hint": brand,
                "cpu_hint": cpu,
                "ram_hint": ram,
                "storage_hint": storage,
                "gpu_hint": gpu,
                "display_hint": display,
                "os_hint": os_name,
                "weight_hint": weight,
                "category_hint_exact": category if category in {"Notebook", "Gaming", "Ultrabook", "2 in 1 Convertible", "Workstation", "Netbook"} else "",
                "category_hint": category,
            })

    return items
