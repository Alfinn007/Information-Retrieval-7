import math
import re
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import DICT_JSON_PATH
from src.constraints import SCREEN_TOLERANCE, parse_constraints
from src.engine import LaptopRecommenderEngine, parse_storage_specs, parse_weight_kg
from src.expander import QueryExpander
from src.preprocessor import TextPreprocessor
from src.repository import load_repository_by_mode

# 30 kueri uji Bahasa Indonesia: 28 kueri layak + 2 kueri mustahil
FEASIBLE_QUERIES: List[str] = [
    # 6 kueri contoh web
    "laptop gaming murah",
    "edit video 16gb 15 inch",
    "kuliah ringan di bawah 8 juta",
    "coding ssd 512gb",
    "laptop 2 in 1 touch screen",
    "laptop macbook",
    # Kebutuhan harian, negasi & domain khusus
    "buat kuliah, nggak buat gaming",
    "bukan laptop gaming",
    "laptop kerja kantoran tahan lama",
    "untuk mahasiswa desain grafis",
    "laptop buat anak sekolah daring hemat",
    "perangkat ringan buat dibawa bepergian",
    "laptop untuk mahasiswa arsitektur 3d",
    "laptop baterai awet untuk rapat zoom",
    # 6 kueri berimbuhan penguji stemming
    "laptop untuk perkuliahan dan pemrograman",
    "laptop buat mendesain dan mengedit video",
    "rekomendasi perangkat pekerjaan akuntansi dan perpajakan",
    "laptop ringan untuk pembelajaran mahasiswa",
    "laptop tangguh buat pengolahan data dan kecerdasan buatan",
    "laptop yang bisa dilipat untuk menggambar ilustrasi",
    # Identitas produk & spesifikasi modern
    "ASUS TUF RTX 4060",
    "ThinkPad RAM 16 GB",
    "Asus ROG gaming",
    "Lenovo ThinkPad tanpa HDD",
    # Harga & spesifikasi
    "ngoding budget 8 juta",
    "laptop 7,5 juta ssd 256gb",
    "berat maksimal 1,5 kg ssd 256gb",
    "yang paling murah di bawah 8 juta",
]

IMPOSSIBLE_QUERIES: List[str] = [
    "gaming RTX 4060 maksimal 5 juta",
    "macbook M3 maksimal 5 juta",
]


def _ram_gb(row: pd.Series) -> int:
    m = re.search(r"(\d+)", str(row.get("ram", "") or ""))
    return int(m.group(1)) if m else 0


def _inches(row: pd.Series) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", str(row.get("display", "") or ""))
    return float(m.group(1)) if m else float("nan")


def _weight_kg(row: pd.Series) -> float:
    return parse_weight_kg(str(row.get("weight", "") or ""))


def _ssd_gb(row: pd.Series) -> int:
    return int(parse_storage_specs(str(row.get("storage", "") or ""))["ssd_gb"])


def _hdd_gb(row: pd.Series) -> int:
    return int(parse_storage_specs(str(row.get("storage", "") or ""))["hdd_gb"])


def _has_dgpu(row: pd.Series) -> bool:
    txt = f"{row.get('category', '')} {row.get('gpu', '')}".lower()
    return bool(
        re.search(
            r"\b(gaming|rtx|gtx|quadro|geforce\s*mx|mx\s*\d{3}|rx\s*[567]\d{2,3}|arc\s*a?\d{3})\b",
            txt,
        )
    )


def _has_gaming_gpu(row: pd.Series) -> bool:
    txt = f"{row.get('category', '')} {row.get('gpu', '')}".lower()
    return bool(
        re.search(
            r"\b(gaming|rtx|gtx|rx\s*[567]\d{2,3}|radeon\s+r9|960m|965m|970m|980m)\b",
            txt,
        )
    )


def _has_strong_cpu(row: pd.Series) -> bool:
    cpu = str(row.get("cpu", "") or "").lower()
    return bool(
        re.search(
            r"\b(i7|i9|ryzen\s*[79]|core\s+ultra\s*[579]|core\s+[579]\b|apple\s+m[1-5])\b",
            cpu,
        )
    )


def _has_good_display(row: pd.Series) -> bool:
    disp = str(row.get("display", "") or "").lower()
    return bool(
        re.search(r"\b(ips|oled|amoled|wuxga|wqxga|qhd|retina|4k|1920x1080|1920x1200|2560x|2880x|3840x)\b", disp)
    )


def check_hard_constraint_violations(query: str, row: pd.Series) -> List[str]:
    """Memeriksa apakah satu baris hasil melanggar syarat wajib eksplisit pada kueri."""
    c, _ = parse_constraints(query)
    violations: List[str] = []
    price = int(row.get("price_idr", 0) or 0)

    if c.price_min is not None:
        if c.price_min_inclusive and price < c.price_min:
            violations.append("price_min")
        elif not c.price_min_inclusive and price <= c.price_min:
            violations.append("price_min")
    if c.price_max is not None:
        if c.price_max_inclusive and price > c.price_max:
            violations.append("price_max")
        elif not c.price_max_inclusive and price >= c.price_max:
            violations.append("price_max")

    ram = _ram_gb(row)
    if c.ram_min is not None:
        if (c.ram_min_inclusive and ram < c.ram_min) or (not c.ram_min_inclusive and ram <= c.ram_min):
            violations.append("ram_min")
    if c.ram_max is not None:
        if ram <= 0 or (c.ram_max_inclusive and ram > c.ram_max) or (not c.ram_max_inclusive and ram >= c.ram_max):
            violations.append("ram_max")

    ssd = _ssd_gb(row)
    if c.ssd_min_gb is not None:
        if (c.ssd_min_inclusive and ssd < c.ssd_min_gb) or (not c.ssd_min_inclusive and ssd <= c.ssd_min_gb):
            violations.append("ssd_min")

    hdd = _hdd_gb(row)
    if c.exclude_hdd and hdd > 0:
        violations.append("exclude_hdd")

    w = _weight_kg(row)
    if c.weight_max_kg is not None:
        if not np.isfinite(w) or ((c.weight_max_inclusive and w > c.weight_max_kg) or (not c.weight_max_inclusive and w >= c.weight_max_kg)):
            violations.append("weight_max")

    inc = _inches(row)
    if c.screen_inch is not None:
        if not np.isfinite(inc) or abs(inc - c.screen_inch) > SCREEN_TOLERANCE:
            violations.append("screen_inch")

    brand = str(row.get("brand", "") or "").strip().lower()
    if c.allowed_brands and brand not in {b.lower() for b in c.allowed_brands}:
        violations.append("allowed_brands")
    elif c.required_brand and brand != c.required_brand.lower():
        violations.append("required_brand")
    if c.excluded_brands and brand in {b.lower() for b in c.excluded_brands}:
        violations.append("excluded_brands")

    name = str(row.get("name", "") or "").lower()
    if c.required_family and not re.search(rf"(?<![a-z0-9]){re.escape(c.required_family.lower())}(?![a-z0-9])", name):
        violations.append("required_family")
    for tok in c.required_model_tokens:
        if not re.search(rf"(?<![a-z0-9]){re.escape(tok.lower())}(?![a-z0-9])", name):
            violations.append(f"model_tok:{tok}")

    if c.required_gpu:
        gpu = str(row.get("gpu", "") or "").lower()
        parts = [re.escape(p) for p in re.split(r"\s+", c.required_gpu.lower()) if p]
        pat = r"(?<![a-z0-9])" + r"\s*".join(parts) + r"(?![a-z0-9])"
        if not re.search(pat, gpu):
            violations.append("required_gpu")

    if c.exclude_gaming and str(row.get("category", "") or "").strip().lower() == "gaming":
        violations.append("exclude_gaming")

    if c.require_touchscreen and "touchscreen" not in str(row.get("display", "") or "").lower():
        violations.append("require_touchscreen")
    if c.require_convertible and not re.search(r"2 in 1|convertible", str(row.get("category", "") or "").lower()):
        violations.append("require_convertible")

    return violations


def rubric_relevance(query: str, row: pd.Series) -> int:
    """
    Rubrik relevansi objektif rel in {0, 1, 2}:
    - 0: melanggar syarat wajib atau tidak sesuai kebutuhan kueri
    - 1: memenuhi syarat wajib dasar (layak pakai)
    - 2: sangat sesuai dengan spesifikasi/skenario kueri
    """
    if check_hard_constraint_violations(query, row):
        return 0

    q = query.lower().strip()
    ram = _ram_gb(row)
    ssd = _ssd_gb(row)
    w = _weight_kg(row)
    inc = _inches(row)
    price = int(row.get("price_idr", 0) or 0)
    brand = str(row.get("brand", "") or "").lower()
    name = str(row.get("name", "") or "").lower()
    cat = str(row.get("category", "") or "").lower()
    os_val = str(row.get("os", "") or "").lower()

    if "gaming murah" in q:
        return 2 if (_has_gaming_gpu(row) and ram >= 8 and ssd >= 256 and price <= 15_000_000) else 1
    if "edit video" in q or "mengedit video" in q or "desain" in q or "mendesain" in q or "arsitektur 3d" in q or "menggambar" in q:
        ideal = (_has_dgpu(row) or "macos" in os_val) and ram >= 16 and ssd >= 512 and _has_good_display(row)
        return 2 if ideal else 1
    if "kuliah" in q or "perkuliahan" in q or "pembelajaran" in q or "sekolah" in q or "kantoran" in q or "akuntansi" in q or "zoom" in q:
        light_ok = (not np.isfinite(w)) or (w <= 1.8)
        return 2 if (ram >= 8 and ssd >= 256 and light_ok and price <= 10_000_000) else 1
    if "coding" in q or "pemrograman" in q or "ngoding" in q or "pengolahan data" in q:
        return 2 if (ram >= 16 and ssd >= 512) else 1
    if "2 in 1" in q or "dilipat" in q:
        is_2in1 = ("2 in 1" in cat or "convertible" in cat) and ("touchscreen" in str(row.get("display", "") or "").lower())
        return 2 if (is_2in1 and ram >= 8 and ssd >= 256) else 1
    if "macbook" in q:
        is_apple_sil = ("macbook" in name) and ("apple m" in str(row.get("cpu", "") or "").lower() or "m1" in name or "m2" in name or "m3" in name or "m4" in name)
        return 2 if is_apple_sil else 1
    if "ringan" in q or "bepergian" in q:
        return 2 if (np.isfinite(w) and w <= 1.5 and ram >= 8 and ssd >= 256) else 1
    if "tuf" in q and "4060" in q:
        return 2 if ("asus" in brand and "tuf" in name and ram >= 16 and ssd >= 512) else 1
    if "thinkpad" in q and "16" in q:
        return 2 if ("thinkpad" in name and ram >= 16 and ssd >= 256) else 1
    if "rog" in q:
        return 2 if ("rog" in name and _has_gaming_gpu(row) and ram >= 16) else 1
    if "tanpa hdd" in q:
        return 2 if ("thinkpad" in name and _hdd_gb(row) == 0 and ssd >= 256 and ram >= 8) else 1
    if "paling murah" in q:
        return 2 if (price <= 5_000_000 and ssd >= 128) else 1
    if "7,5 juta" in q or "8 juta" in q or "1,5 kg" in q:
        return 2 if (ram >= 8 and ssd >= 256 and _has_strong_cpu(row)) else 1

    return 1


def precision_at_k(rels: List[int], k: int = 5, threshold: int = 1) -> float:
    if k <= 0 or not rels:
        return 0.0
    top_k = rels[:k]
    return sum(1 for r in top_k if r >= threshold) / float(k)


def ndcg_at_k(rels: List[int], k: int = 5) -> float:
    if k <= 0 or not rels:
        return 0.0
    top_k = rels[:k]

    def _dcg(seq: List[int]) -> float:
        return sum(((2 ** r) - 1) / math.log2(idx + 2) for idx, r in enumerate(seq))

    dcg = _dcg(top_k)
    idcg = _dcg(sorted(top_k, reverse=True))
    return (dcg / idcg) if idcg > 0 else 0.0


def _build_engine_for_mode(repo, mode: str) -> LaptopRecommenderEngine:
    if mode == "no_expansion":
        pre = TextPreprocessor(use_stemming=False)
        exp = QueryExpander(DICT_JSON_PATH, preprocessor=pre)
        eng = LaptopRecommenderEngine(repo, pre, exp)
        eng.fit_index()
        return eng
    if mode == "stemming_only":
        pre = TextPreprocessor(use_stemming=True)
        # Nonaktifkan kamus ekspansi untuk mengisolasi efek stemming saja
        exp = QueryExpander(DICT_JSON_PATH, preprocessor=pre)
        exp.dictionary = {}
        exp._phrase_patterns = []
        eng = LaptopRecommenderEngine(repo, pre, exp)
        eng.fit_index()
        return eng
    if mode == "with_expansion":
        pre = TextPreprocessor(use_stemming=True)
        exp = QueryExpander(DICT_JSON_PATH, preprocessor=pre)
        eng = LaptopRecommenderEngine(repo, pre, exp)
        eng.fit_index()
        return eng
    raise ValueError(f"Mode tidak dikenal: {mode}")


def run_ablation(mode_filter: Optional[str] = None, save_csv: bool = True) -> pd.DataFrame:
    repo, data_mode, _ = load_repository_by_mode()
    modes = [mode_filter] if mode_filter else ["no_expansion", "stemming_only", "with_expansion"]

    summary_rows: List[Dict] = []
    detail_rows: List[Dict] = []

    for mode in modes:
        eng = _build_engine_for_mode(repo, mode)
        use_exp = (mode == "with_expansion")

        covered_feasible = 0
        p5_rel1_list: List[float] = []
        p5_rel2_list: List[float] = []
        ndcg5_list: List[float] = []
        cand_counts: List[int] = []
        total_violations = 0

        for q in FEASIBLE_QUERIES:
            out = eng.search(q, top_n=5, use_expansion=use_exp)
            n_cands = int(out.total_candidates)
            cand_counts.append(n_cands)
            if n_cands > 0 and not out.results.empty:
                covered_feasible += 1

            rels: List[int] = []
            q_viols = 0
            for rank, (_, row) in enumerate(out.results.head(5).iterrows(), start=1):
                viols = check_hard_constraint_violations(q, row)
                q_viols += len(viols)
                rel = rubric_relevance(q, row)
                rels.append(rel)
                detail_rows.append({
                    "data_mode": data_mode,
                    "mode": mode,
                    "query": q,
                    "rank": rank,
                    "id": row.get("id", ""),
                    "brand": row.get("brand", ""),
                    "name": row.get("name", ""),
                    "price_idr": int(row.get("price_idr", 0) or 0),
                    "relevance": rel,
                    "violations": ",".join(viols),
                })

            total_violations += q_viols
            p5_rel1_list.append(precision_at_k(rels, k=5, threshold=1))
            p5_rel2_list.append(precision_at_k(rels, k=5, threshold=2))
            ndcg5_list.append(ndcg_at_k(rels, k=5))

        rejected_impossible = 0
        for q_imp in IMPOSSIBLE_QUERIES:
            out_imp = eng.search(q_imp, top_n=5, use_expansion=use_exp)
            if int(out_imp.total_candidates) == 0 and out_imp.results.empty:
                rejected_impossible += 1

        n_feas = len(FEASIBLE_QUERIES)
        summary_rows.append({
            "data_mode": data_mode,
            "mode": mode,
            "coverage_str": f"{covered_feasible}/{n_feas} ({covered_feasible / n_feas * 100:.1f}%)",
            "precision_at_5_rel1": round(float(np.mean(p5_rel1_list)), 4),
            "precision_at_5_rel2": round(float(np.mean(p5_rel2_list)), 4),
            "ndcg_at_5": round(float(np.mean(ndcg5_list)), 4),
            "avg_candidates": round(float(np.mean(cand_counts)), 2),
            "median_candidates": round(float(np.median(cand_counts)), 1),
            "violations": total_violations,
            "impossible_rejected": f"{rejected_impossible}/{len(IMPOSSIBLE_QUERIES)} ({rejected_impossible / len(IMPOSSIBLE_QUERIES) * 100:.1f}%)",
        })

    df_summary = pd.DataFrame(summary_rows)
    if save_csv:
        out_dir = Path(__file__).resolve().parent
        df_summary.to_csv(out_dir / "ablation_summary.csv", index=False)
        pd.DataFrame(detail_rows).to_csv(out_dir / "ablation_details.csv", index=False)

    return df_summary


def main():
    mode_arg: Optional[str] = None
    if "--mode" in sys.argv:
        idx = sys.argv.index("--mode")
        if idx + 1 < len(sys.argv):
            mode_arg = sys.argv[idx + 1].strip()

    df_sum = run_ablation(mode_filter=mode_arg, save_csv=True)
    print(df_sum.to_string(index=False))


if __name__ == "__main__":
    main()