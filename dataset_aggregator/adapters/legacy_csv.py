"""Adapter dataset bawaan (data/raw/laptop_price.csv) ke skema agregator."""
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from src.config import EURO_TO_IDR_RATE, LEGACY_CSV_PATH


def load_legacy_catalog(
    legacy_csv_path: Path = LEGACY_CSV_PATH,
    euro_to_idr: int = EURO_TO_IDR_RATE,
) -> List[Dict[str, Any]]:
    """Muat katalog laptop legacy (EUR) sebagai lapisan referensi historis."""
    path = Path(legacy_csv_path)
    if not path.exists():
        print(f"[!] File legacy tidak ditemukan: {path}", flush=True)
        return []

    df = pd.read_csv(path, encoding="latin1")
    items: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        company = str(row.get("Company") or "").strip()
        product = str(row.get("Product") or "").strip()
        if not product:
            continue

        raw_name = (
            product
            if not company or product.lower().startswith(company.lower())
            else f"{company} {product}"
        )
        inches = str(row.get("Inches") or "").strip()
        res = str(row.get("ScreenResolution") or "").strip()
        display = f"{inches} inch {res}".strip() if inches else res

        try:
            price_eur = float(row.get("Price_euros") or 0)
        except (TypeError, ValueError):
            price_eur = 0.0

        items.append({
            "source": f"legacy:{path.name}",
            "price_source": "estimasi_katalog",
            "url": "",
            "raw_name": raw_name,
            "raw_description": "",
            "price_idr": int(round(price_eur * float(euro_to_idr))),
            "brand_hint": company,
            "cpu_hint": str(row.get("Cpu") or "").strip(),
            "ram_hint": str(row.get("Ram") or "").strip(),
            "storage_hint": str(row.get("Memory") or "").strip(),
            "gpu_hint": str(row.get("Gpu") or "").strip(),
            "display_hint": display,
            "os_hint": str(row.get("OpSys") or "").strip(),
            "weight_hint": str(row.get("Weight") or "").strip(),
            "category_hint_exact": str(row.get("TypeName") or "").strip(),
            "category_hint": str(row.get("TypeName") or "").strip(),
        })

    print(f"[legacy] selesai | terkumpul={len(items)}", flush=True)
    return items
