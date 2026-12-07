"""
Evaluator Relevansi Otomatis Berbasis Rubrik Spesifikasi Objektif (0, 1, 2).
Menjalankan eksperimen 3 mode (no_expansion, stemming_only, with_expansion),
memberi label relevansi terukur pada evaluation/annotation_sheet.csv,
dan menghitung metrik Precision@5 (rel>=1), Precision@5 (rel==2), serta nDCG@5
melalui evaluation/compute_human_metrics.py.
"""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluation.compute_human_metrics import evaluate_human_metrics
from evaluation.run_expansion_experiment import count_violations, run_experiment
from src.constraints import parse_constraints
from src.engine import parse_storage_specs, parse_weight_kg


def _extract_ram_gb(ram_str: str) -> int:
    m = re.search(r"(\d+)", str(ram_str or ""))
    return int(m.group(1)) if m else 0


def _extract_inches(display_str: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", str(display_str or ""))
    return float(m.group(1)) if m else float("nan")


def score_query_product_relevance(query: str, row: pd.Series) -> int:
    """
    Rubrik relevansi bertingkat objektif rel ∈ {0, 1, 2}:
    - 0: melanggar constraint wajib / kategori atau spesifikasi bertentangan dengan maksud kueri.
    - 2: memenuhi seluruh constraint wajib DAN memenuhi spesifikasi ideal skenario kueri.
    - 1: memenuhi seluruh constraint wajib dengan spesifikasi layak tingkat dasar.
    """
    constraints, _ = parse_constraints(query)
    if count_violations(row, constraints) > 0:
        return 0

    q = query.lower()
    cat = str(row.get("category", "")).lower()
    cpu = str(row.get("cpu", "")).lower()
    gpu = str(row.get("gpu", "")).lower()
    disp = str(row.get("display", "")).lower()
    brand = str(row.get("brand", "")).lower()
    name = str(row.get("name", "")).lower()
    ram = _extract_ram_gb(row.get("ram", ""))
    stor = parse_storage_specs(str(row.get("storage", "")))
    has_ssd = (stor["ssd_gb"] > 0) or (stor["flash_gb"] > 0)
    weight = parse_weight_kg(row.get("weight", ""))
    inches = _extract_inches(disp)

    has_gaming_gpu = bool(re.search(r"rtx|gtx|rx\s*[567]\d{2,3}|960m|965m|970m|980m", gpu))
    has_dedicated_gpu = has_gaming_gpu or bool(re.search(r"quadro|mx\s*\d{3}|940mx|950m|radeon\s+r7|arc\s+a\d{3}", gpu))
    has_good_cpu = bool(re.search(r"i[579]|ryzen\s*[579]|core\s+ultra|core\s+[579]\b|apple\s+m[1-4]|xeon", cpu))
    has_good_screen = bool(re.search(r"1920x1080|1920x1200|2560x|2880x|3840x|fhd|wuxga|qhd|4k|oled|ips|retina", disp))

    # 1. Identitas produk eksplisit (MacBook, ThinkPad, ROG, TUF)
    if "macbook" in q:
        return 2 if ("apple" in brand and "macbook" in name and has_ssd) else 1
    if "thinkpad" in q:
        return 2 if ("thinkpad" in name and has_ssd and ram >= 8) else 1
    if "rog" in q:
        return 2 if ("rog" in name and has_gaming_gpu and ram >= 8) else 1
    if "tuf" in q:
        return 2 if ("tuf" in name and has_gaming_gpu and ram >= 8) else 1

    # 2. 2-in-1 / Lipat / Touchscreen
    if any(k in q for k in ("2 in 1", "dilipat", "touch screen", "touchscreen")):
        is_2in1 = ("2 in 1" in cat or "convertible" in cat)
        has_touch = "touchscreen" in disp
        if is_2in1 and (has_touch or has_good_screen) and has_ssd:
            return 2
        return 1 if (is_2in1 or has_touch) else 0

    # 3. Gaming (positif, bukan negasi)
    if "gaming" in q and not constraints.exclude_gaming and not constraints.gaming_negated:
        if has_gaming_gpu and ram >= 8 and has_ssd:
            return 2
        return 1 if (has_gaming_gpu or cat == "gaming") else 0

    # 4. Edit video / Desain / Arsitektur 3D / Menggambar
    if any(k in q for k in ("edit video", "mengedit", "desain", "mendesain", "arsitektur", "3d", "menggambar", "ilustrasi")):
        if has_dedicated_gpu and ram >= 8 and has_ssd and has_good_screen:
            return 2
        if has_dedicated_gpu and ram >= 8:
            return 2 if ("3d" not in q and "arsitektur" not in q) else 1
        return 1

    # 5. AI / Pengolahan data / Coding / Pemrograman
    if any(k in q for k in ("pengolahan data", "kecerdasan buatan", "coding", "ngoding", "pemrograman")):
        if has_good_cpu and ram >= 8 and has_ssd:
            return 2
        return 1

    # 6. Mobilitas ringan / Bepergian / Baterai awet
    if any(k in q for k in ("bepergian", "baterai awet", "kuliah ringan", "ringan")):
        is_light = (cat == "ultrabook") or (pd.notna(weight) and weight <= 1.55) or (pd.notna(inches) and inches <= 14.5)
        if is_light and has_ssd and ram >= 8:
            return 2
        if is_light and has_ssd:
            return 2 if ("hemat" in q or "8 juta" in q) else 1
        return 1

    # 7. Kuliah / Sekolah / Kantor / Akuntansi / Pembelajaran / Bukan Gaming
    if any(k in q for k in ("kuliah", "perkuliahan", "sekolah", "daring", "pembelajaran", "kantor", "kantoran", "akuntansi", "perpajakan", "bukan laptop gaming")):
        if has_ssd and ram >= 8 and has_good_cpu:
            return 2
        if has_ssd and (ram >= 8 or ("sekolah" in q or "hemat" in q)):
            return 2
        return 1

    # 8. Kueri filter spesifikasi / harga murni
    if has_ssd and ram >= 8 and has_good_cpu:
        return 2
    return 1


def main():
    eval_dir = Path(__file__).resolve().parent
    # Jalankan eksperimen 3-mode terlebih dahulu
    stats = run_experiment(out_dir=eval_dir)
    print(f"[+] Eksperimen selesai: {stats}")

    sheet_path = eval_dir / "annotation_sheet.csv"
    results_path = eval_dir / "expansion_results.csv"
    summary_path = eval_dir / "expansion_summary.csv"

    df_ann = pd.read_csv(sheet_path, dtype=str, keep_default_na=False)
    df_res = pd.read_csv(results_path)
    df_sum = pd.read_csv(summary_path)

    # Terapkan rubrik relevansi objektif ke seluruh pasangan unik di annotation_sheet.csv
    labels = []
    for _, row in df_ann.iterrows():
        lbl = score_query_product_relevance(row["query"], row)
        labels.append(str(lbl))
    df_ann["relevance_label"] = labels
    df_ann.to_csv(sheet_path, index=False)

    report = evaluate_human_metrics(df_res, df_ann, df_summary=df_sum, k=5)

    # Gabungkan statistik cakupan & rata-rata kandidat per mode
    feas_sum = df_sum[df_sum["query_type"] == "feasible"]
    cand_stats = feas_sum.groupby("mode", sort=False).agg(
        Feasible_Covered=("returned_count", lambda s: int((s > 0).sum())),
        Mean_Candidates=("total_candidates", "mean"),
        Median_Candidates=("total_candidates", "median"),
        Total_Violations=("constraint_violations", "sum"),
    ).round(2)

    combined = report["summary_df"].join(cand_stats)
    combined["Impossible_Rejected"] = [
        f"{report['impossible_rejection'][m]['rejected']}/{report['impossible_rejection'][m]['total']}"
        for m in combined.index
    ]

    combined.to_csv(eval_dir / "rubric_metrics_summary.csv")
    report["per_query_df"].to_csv(eval_dir / "rubric_per_query.csv", index=False)

    print("\n=== RINGKASAN METRIK EVALUASI RUBRIK OTOMATIS (30 KUERI: 28 LAYAK + 2 MUSTAHIL) ===")
    print(combined.to_string())
    print("\n[+] Tersimpan ke evaluation/rubric_metrics_summary.csv & evaluation/rubric_per_query.csv")


if __name__ == "__main__":
    main()
