"""Validator kontrak skema & anti-noise untuk data hasil agregasi."""
import re
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dataset_aggregator.normalizer import ACCESSORY_KEYWORDS, NON_LAPTOP_KEYWORDS
from src.engine import parse_storage_specs

MIN_PRICE_IDR = 1_500_000
MAX_PRICE_IDR = 200_000_000


def validate_record(rec: Dict) -> Tuple[bool, Optional[str]]:
    """Periksa apakah satu record layak masuk katalog laptop engine."""
    raw_name = str(rec.get("raw_name") or rec.get("name") or "").strip()
    if not raw_name:
        return False, "nama_kosong"

    if ACCESSORY_KEYWORDS.search(raw_name) or NON_LAPTOP_KEYWORDS.search(raw_name):
        return False, "aksesoris_non_laptop"

    brand = str(rec.get("brand") or "").strip()
    name = str(rec.get("name") or "").strip()
    if not brand or not name:
        return False, "identitas_tidak_lengkap"

    try:
        price = int(rec.get("price_idr") or 0)
    except (TypeError, ValueError):
        return False, "harga_tidak_valid"
    if price < MIN_PRICE_IDR or price > MAX_PRICE_IDR:
        return False, "harga_di_luar_rentang"

    cpu = str(rec.get("cpu") or "").strip()
    ram = str(rec.get("ram") or "").strip()
    if not cpu and not ram:
        return False, "spesifikasi_cpu_ram_kosong"

    if ram and not re.match(r"^\d+GB$", ram, flags=re.I):
        return False, "format_ram_tidak_valid"

    display = str(rec.get("display") or "").strip()
    if display:
        m_in = re.match(r"^(\d+(?:\.\d+)?)\s*inch\b", display, flags=re.I)
        if not m_in:
            return False, "display_harus_diawali_inci"
        inches = float(m_in.group(1))
        if inches < 10.0 or inches > 18.5:
            return False, "ukuran_layar_tidak_wajar"

    storage = str(rec.get("storage") or "").strip()
    if storage:
        specs = parse_storage_specs(storage)
        if specs["total_gb"] <= 0:
            return False, "format_storage_tidak_terbaca"

    return True, None
