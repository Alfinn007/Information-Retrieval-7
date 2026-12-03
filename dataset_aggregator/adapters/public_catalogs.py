"""Adapter dataset katalog laptop publik terbuka dari GitHub (layer referensi global)."""
import io
import re
from typing import Any, Dict, List, Optional

import pandas as pd

from dataset_aggregator.adapters.external_csv import EURO_TO_IDR, INR_TO_IDR, USD_TO_IDR
from dataset_aggregator.fetcher import PoliteFetcher
from dataset_aggregator.normalizer import _clean_invisible, _extract_cpu, _extract_display, _extract_storage

PUBLIC_SOURCES = [
    (
        "alexeygrigorev",
        "https://raw.githubusercontent.com/alexeygrigorev/datasets/master/laptops.csv",
    ),
    (
        "amazon_milad",
        "https://raw.githubusercontent.com/MiladNooraei/Amazon-Laptop-Analysis/main/Phase%201%20-%20Data%20Scraping/laptops_dataset.csv",
    ),
    (
        "amazon_juju",
        "https://raw.githubusercontent.com/JuJu2181/Amazon-Laptop-Data-Scraping-And-Visualization/master/data.csv",
    ),
    (
        "flipkart_manjit",
        "https://raw.githubusercontent.com/manjit-baishya-datascience/Flipkart-Laptop-Listing-EDA/main/laptop_price.csv",
    ),
]

_GENERIC_SERIES = {"", "laptop", "notebook", "pc", "computer", "ultrabook", "gaming laptop"}


def _clean_cell(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = _clean_invisible(val).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def _parse_money_float(val: Any) -> Optional[float]:
    s = _clean_cell(val)
    if not s:
        return None
    cleaned = re.sub(r"[^\d.]", "", s)
    if not cleaned:
        return None
    try:
        num = float(cleaned)
        return num if num > 0 else None
    except ValueError:
        return None


def _parse_alexey(csv_text: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    df = pd.read_csv(io.StringIO(csv_text))
    items: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        if limit is not None and len(items) >= limit:
            break
        laptop = _clean_cell(row.get("Laptop"))
        brand = _clean_cell(row.get("Brand"))
        price_eur = _parse_money_float(row.get("Final Price"))
        if not laptop or not price_eur:
            continue

        cpu_col = _clean_cell(row.get("CPU"))
        cpu_hint = _extract_cpu(laptop) or cpu_col

        ram_val = _parse_money_float(row.get("RAM"))
        ram_hint = f"{int(round(ram_val))}GB" if ram_val else ""

        stor_val = _parse_money_float(row.get("Storage"))
        stor_type = _clean_cell(row.get("Storage type")).lower()
        storage_hint = ""
        if stor_val:
            stor_num = int(round(stor_val))
            cap = f"{max(1, round(stor_num / 1000))}TB" if stor_num >= 1000 else f"{stor_num}GB"
            if "emmc" in stor_type:
                storage_hint = f"{cap} Flash Storage"
            elif "hdd" in stor_type:
                storage_hint = f"{cap} HDD"
            else:
                storage_hint = f"{cap} SSD"

        gpu_col = _clean_cell(row.get("GPU"))
        screen_val = _parse_money_float(row.get("Screen"))
        touch_flag = _clean_cell(row.get("Touch")).lower() == "yes"
        touch_word = "Touchscreen" if touch_flag else ""

        display_hint = ""
        if screen_val and 10.0 <= screen_val <= 18.5:
            inch_str = f"{screen_val:g}"
            parsed_disp = _extract_display(f"{inch_str} inch {touch_word} {laptop}".strip())
            display_hint = parsed_disp or f"{inch_str} inch {touch_word}".strip()

        raw_desc = ", ".join(p for p in (cpu_col, ram_hint, storage_hint, gpu_col, touch_word) if p)
        items.append({
            "source": "public:alexey_laptops.csv",
            "price_source": "estimasi_katalog",
            "url": "",
            "raw_name": laptop,
            "raw_description": raw_desc,
            "price_idr": int(round(price_eur * EURO_TO_IDR)),
            "brand_hint": brand,
            "cpu_hint": cpu_hint,
            "ram_hint": ram_hint,
            "storage_hint": storage_hint,
            "gpu_hint": gpu_col,
            "display_hint": display_hint,
            "os_hint": "",
            "weight_hint": "",
            "category_hint": "",
        })
    return items


def _parse_amazon_milad(csv_text: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    df = pd.read_csv(io.StringIO(csv_text))
    items: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        if limit is not None and len(items) >= limit:
            break
        brand = _clean_cell(row.get("Brand"))
        price_usd = _parse_money_float(row.get("Price($)"))
        proc = _clean_cell(row.get("Processor"))
        ram = _clean_cell(row.get("RAM"))
        if not brand or not price_usd or (not proc and not ram):
            continue

        series = _clean_cell(row.get("Series"))
        model_no = _clean_cell(row.get("Item model number"))
        if series.lower() in _GENERIC_SERIES:
            model_part = model_no
        elif model_no and model_no.lower() not in series.lower():
            model_part = f"{series} {model_no}".strip()
        else:
            model_part = series

        screen_raw = _clean_cell(row.get("Standing screen display size"))
        m_in = re.search(r"(\d+(?:\.\d+)?)", screen_raw)
        inch_str = f"{float(m_in.group(1)):g}" if m_in else ""

        if not model_part:
            if not inch_str:
                continue
            model_part = f"{inch_str} Laptop"

        raw_name = model_part if model_part.lower().startswith(brand.lower()) else f"{brand} {model_part}".strip()

        res = _clean_cell(row.get("Screen Resolution")) or _clean_cell(row.get("Max Screen Resolution"))
        res = re.sub(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", r"\1x\2", res)
        res = re.sub(r"\s*Pixels$", "", res, flags=re.I).strip()
        display_hint = f"{inch_str} inch {res}".strip() if inch_str else ""

        hard_drive = _clean_cell(row.get("Hard Drive"))
        gpu = _clean_cell(row.get("Graphics Coprocessor"))
        card_desc = _clean_cell(row.get("Card Description"))
        os_name = _clean_cell(row.get("Operating System"))
        weight = _clean_cell(row.get("Item Weight"))

        desc_parts = [proc, ram, hard_drive, gpu, card_desc, display_hint, os_name, weight]
        items.append({
            "source": "public:amazon_milad.csv",
            "price_source": "estimasi_katalog",
            "url": "",
            "raw_name": raw_name,
            "raw_description": ", ".join(p for p in desc_parts if p),
            "price_idr": int(round(price_usd * USD_TO_IDR)),
            "brand_hint": brand,
            "cpu_hint": proc,
            "ram_hint": ram,
            "storage_hint": hard_drive,
            "gpu_hint": gpu,
            "display_hint": display_hint,
            "os_hint": os_name,
            "weight_hint": weight,
            "category_hint": "",
        })
    return items


def _parse_amazon_juju(csv_text: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    df = pd.read_csv(io.StringIO(csv_text))
    items: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        if limit is not None and len(items) >= limit:
            break
        title = _clean_cell(row.get("Title"))
        price_usd = _parse_money_float(row.get("Price"))
        if not title or not price_usd:
            continue

        brand = _clean_cell(row.get("Brand"))
        cpu_col = _clean_cell(row.get("CPU_Model"))
        cpu_hint = _extract_cpu(title) or cpu_col

        ram = _clean_cell(row.get("Ram"))
        disk = _clean_cell(row.get("Disk_size"))
        title_storage = _extract_storage(title)
        # Jangan timpa '64GB Flash Storage' di judul dengan angka polos '64 GB' tanpa tipe drive
        storage_hint = "" if (title_storage and disk and not re.search(r"ssd|hdd|emmc|flash|nvme|hybrid", disk, flags=re.I)) else disk

        gpu = _clean_cell(row.get("Graphics"))
        screen_raw = _clean_cell(row.get("Screen_Size"))
        m_in = re.search(r"(\d+(?:\.\d+)?)", screen_raw)
        inch_str = f"{float(m_in.group(1)):g}" if m_in else ""
        res = _clean_cell(row.get("Resolution"))
        res = re.sub(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", r"\1x\2", res)
        display_hint = f"{inch_str} inch {res}".strip() if inch_str else ""

        os_name = _clean_cell(row.get("Operating_System"))
        weight = _clean_cell(row.get("Weight"))

        desc_parts = [cpu_col, ram, disk, gpu, display_hint, os_name, weight]
        items.append({
            "source": "public:amazon_juju.csv",
            "price_source": "estimasi_katalog",
            "url": "",
            "raw_name": title,
            "raw_description": ", ".join(p for p in desc_parts if p),
            "price_idr": int(round(price_usd * USD_TO_IDR)),
            "brand_hint": brand,
            "cpu_hint": cpu_hint,
            "ram_hint": ram,
            "storage_hint": storage_hint,
            "gpu_hint": gpu,
            "display_hint": display_hint,
            "os_hint": os_name,
            "weight_hint": weight,
            "category_hint": "",
        })
    return items


def _parse_flipkart_manjit(csv_text: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    df = pd.read_csv(io.StringIO(csv_text))
    items: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        if limit is not None and len(items) >= limit:
            break
        title = _clean_cell(row.get("laptop"))
        price_inr = _parse_money_float(row.get("price"))
        if not title or not price_inr:
            continue

        items.append({
            "source": "public:flipkart_manjit.csv",
            "price_source": "estimasi_katalog",
            "url": "",
            "raw_name": title,
            "raw_description": "",
            "price_idr": int(round(price_inr * INR_TO_IDR)),
            "brand_hint": "",
            "category_hint": "",
        })
    return items


_PARSERS = {
    "alexeygrigorev": _parse_alexey,
    "amazon_milad": _parse_amazon_milad,
    "amazon_juju": _parse_amazon_juju,
    "flipkart_manjit": _parse_flipkart_manjit,
}


def fetch_public_catalogs(
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refresh: bool = False,
) -> List[Dict[str, Any]]:
    """Ambil dataset katalog laptop publik terverifikasi dari GitHub & cache lokal."""
    all_items: List[Dict[str, Any]] = []

    for name, url in PUBLIC_SOURCES:
        csv_text = fetcher.get(url, refresh=refresh)
        if not csv_text:
            print(f"[public:{name}] gagal diunduh / dilewati.", flush=True)
            continue
        parser_fn = _PARSERS[name]
        try:
            parsed = parser_fn(csv_text, limit=limit)
        except Exception as exc:
            print(f"[public:{name}] gagal parse CSV: {exc}", flush=True)
            continue
        all_items.extend(parsed)
        print(f"[public:{name}] terkumpul={len(parsed)}", flush=True)

    return all_items
