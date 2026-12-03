"""Deduplikasi kanonikal lintas sumber & penggabungan penawaran harga."""
import re
from typing import Any, Dict, List, Tuple

from src.engine import parse_storage_specs

EXPORT_COLUMNS = [
    "id", "brand", "name", "category", "display", "cpu", "ram", "storage",
    "gpu", "os", "weight", "price_idr", "url", "source", "price_source",
    "offers_count", "price_min_idr", "price_max_idr", "sources", "updated_at",
]


def _norm_model(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()
    return re.sub(r"\s+", " ", s)


def _norm_cpu_key(cpu: str) -> str:
    s = str(cpu or "").lower()
    s = s.replace("intel", "").replace("amd", "").replace("qualcomm", "")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _norm_gpu_key(gpu: str) -> str:
    s = str(gpu or "").lower()
    m = re.search(r"\b(rtx\s*\d{3,4}(?:\s*ti)?|gtx\s*\d{3,4}(?:\s*ti)?|rx\s*\d{3,4}|mx\s*\d{3}|quadro\s*[a-z]?\d{3,4}|arc\s*a?\d{3}m?)\b", s)
    if m:
        return re.sub(r"\s+", "", m.group(1))
    return "igpu"


def _screen_bucket(display: str) -> str:
    m = re.match(r"^(\d+(?:\.\d+)?)", str(display or "").strip())
    if not m:
        return ""
    return f"{round(float(m.group(1)), 1):.1f}"


def canonical_key(rec: Dict[str, Any]) -> tuple:
    """Kunci kanonikal berbasis spesifikasi inti untuk mendeteksi overlap lintas sumber."""
    stor = parse_storage_specs(str(rec.get("storage") or ""))
    ram_m = re.search(r"(\d+)", str(rec.get("ram") or ""))
    ram_gb = int(ram_m.group(1)) if ram_m else 0
    return (
        str(rec.get("brand") or "").strip().lower(),
        _norm_model(str(rec.get("name") or "")),
        _norm_cpu_key(str(rec.get("cpu") or "")),
        ram_gb,
        stor["ssd_gb"],
        stor["hdd_gb"],
        _norm_gpu_key(str(rec.get("gpu") or "")),
        _screen_bucket(str(rec.get("display") or "")),
    )


def merge_and_deduplicate(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Gabungkan record duplikat lintas toko/dataset:
    - 'toko_indonesia' selalu mengalahkan 'estimasi_katalog'.
    - Pada tier yang sama, pilih harga IDR termurah sebagai harga utama.
    - Lengkapi field spek yang kosong (weight/display/gpu/os) dari duplikat lain.
    """
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    for rec in records:
        key = canonical_key(rec)
        groups.setdefault(key, []).append(rec)

    deduped: List[Dict[str, Any]] = []
    by_source: Dict[str, int] = {}

    for idx, (_, items) in enumerate(groups.items(), start=1):
        # Urutkan: toko_indonesia (rank 0) sebelum estimasi_katalog (rank 1), lalu harga termurah
        ordered = sorted(
            items,
            key=lambda r: (
                0 if r.get("price_source") == "toko_indonesia" else 1,
                int(r.get("price_idr") or 0),
            ),
        )
        primary = dict(ordered[0])
        tier_items = [r for r in ordered if r.get("price_source") == primary.get("price_source")]
        tier_prices = [int(r["price_idr"]) for r in tier_items if int(r.get("price_idr") or 0) > 0]

        for col in ("weight", "display", "gpu", "os", "storage", "cpu", "ram"):
            if not primary.get(col):
                for other in ordered:
                    if other.get(col):
                        primary[col] = other[col]
                        break
            elif col in ("display", "gpu", "cpu"):
                # Pilih teks deskripsi spesifikasi yang paling informatif bila masih pada komponen yang sama
                best_val = max((str(o.get(col) or "") for o in ordered), key=len)
                if len(best_val) > len(str(primary.get(col) or "")):
                    primary[col] = best_val

        unique_sources = list(dict.fromkeys(str(r.get("source") or "") for r in ordered if r.get("source")))
        primary["id"] = f"agg_{idx:04d}"
        primary["offers_count"] = len(ordered)
        primary["price_min_idr"] = min(tier_prices) if tier_prices else int(primary.get("price_idr") or 0)
        primary["price_max_idr"] = max(tier_prices) if tier_prices else int(primary.get("price_idr") or 0)
        primary["sources"] = "; ".join(unique_sources)

        clean_row = {col: primary.get(col, "") for col in EXPORT_COLUMNS}
        deduped.append(clean_row)

        src = str(clean_row.get("source") or "unknown")
        by_source[src] = by_source.get(src, 0) + 1

    stats = {
        "raw_count": len(records),
        "unique_count": len(deduped),
        "overlap_removed": len(records) - len(deduped),
        "by_primary_source": by_source,
    }
    return deduped, stats
