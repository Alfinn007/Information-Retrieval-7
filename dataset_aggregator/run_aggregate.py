"""CLI orkestrasi pengumpulan, normalisasi, validasi, dan deduplikasi katalog laptop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dataset_aggregator.adapters.agres import fetch_agres
from dataset_aggregator.adapters.anugrahpratama import fetch_anugrahpratama
from dataset_aggregator.adapters.external_csv import load_external_csvs
from dataset_aggregator.adapters.itgaleri import fetch_itgaleri
from dataset_aggregator.adapters.kliknklik import fetch_kliknklik
from dataset_aggregator.adapters.legacy_csv import load_legacy_catalog
from dataset_aggregator.adapters.public_catalogs import fetch_public_catalogs
from dataset_aggregator.deduplicator import EXPORT_COLUMNS, merge_and_deduplicate
from dataset_aggregator.fetcher import PoliteFetcher
from dataset_aggregator.normalizer import normalize_raw_item
from dataset_aggregator.validator import validate_record

BASE_AGG_DIR = Path(__file__).resolve().parent
DEFAULT_CACHE_DIR = BASE_AGG_DIR / "cache"
DEFAULT_EXTERNAL_DIR = BASE_AGG_DIR / "external"
DEFAULT_OUTPUT_PATH = BASE_AGG_DIR / "output" / "laptops_aggregated.csv"
DEFAULT_REPORT_PATH = BASE_AGG_DIR / "output" / "report.json"
APP_SCRAPED_PATH = ROOT / "data" / "scraped" / "laptops_new.csv"
DEFAULT_SOURCES_STR = "kliknklik,anugrahpratama,itgaleri,agres,legacy,public,external"

ONLINE_ADAPTERS = {
    "agres": fetch_agres,
    "kliknklik": fetch_kliknklik,
    "anugrahpratama": fetch_anugrahpratama,
    "itgaleri": fetch_itgaleri,
    "public": fetch_public_catalogs,
}
LOCAL_SOURCES = {"legacy", "external"}


def run_aggregation(
    sources: List[str],
    limit: Optional[int] = None,
    delay_sec: float = 1.0,
    refresh: bool = False,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    publish: bool = False,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    external_dir: Path = DEFAULT_EXTERNAL_DIR,
    max_errors: int = 4,
    sequential: bool = False,
    cache_only: bool = False,
) -> Dict:
    fetcher = PoliteFetcher(
        cache_dir=cache_dir,
        delay_sec=delay_sec,
        max_consecutive_errors=max_errors,
        cache_only=cache_only,
    )

    ordered_sources: List[str] = []
    for src in sources:
        src_clean = src.strip().lower()
        if not src_clean:
            continue
        if src_clean not in ONLINE_ADAPTERS and src_clean not in LOCAL_SOURCES:
            print(f"[!] Sumber tidak dikenal dilewati: {src}", flush=True)
            continue
        if src_clean not in ordered_sources:
            ordered_sources.append(src_clean)

    online_sources = [s for s in ordered_sources if s in ONLINE_ADAPTERS]
    results_by_source: Dict[str, List[Dict]] = {}

    if not sequential and len(online_sources) > 1:
        print(
            f"[*] Mengambil {len(online_sources)} sumber online secara paralel: {', '.join(online_sources)}",
            flush=True,
        )
        with ThreadPoolExecutor(max_workers=len(online_sources)) as pool:
            futures = {
                src: pool.submit(ONLINE_ADAPTERS[src], fetcher, limit=limit, refresh=refresh)
                for src in online_sources
            }
            for src, fut in futures.items():
                try:
                    results_by_source[src] = fut.result()
                except Exception as exc:
                    print(f"[!] Sumber '{src}' mengalami error: {exc}", flush=True)
                    results_by_source[src] = []
    else:
        for src in online_sources:
            print(f"[*] Mengambil sumber '{src}'...", flush=True)
            results_by_source[src] = ONLINE_ADAPTERS[src](fetcher, limit=limit, refresh=refresh)

    if "legacy" in ordered_sources:
        results_by_source["legacy"] = load_legacy_catalog()

    if "external" in ordered_sources:
        results_by_source["external"] = load_external_csvs(external_dir)

    raw_items: List[Dict] = []
    source_raw_counts: Dict[str, int] = {}
    for src in ordered_sources:
        fetched = results_by_source.get(src, [])
        source_raw_counts[src] = len(fetched)
        raw_items.extend(fetched)
        print(f"[+] Sumber '{src}': {len(fetched)} item mentah terkumpul.", flush=True)

    valid_records: List[Dict] = []
    rejected_reasons: Dict[str, int] = {}
    for raw in raw_items:
        norm = normalize_raw_item(raw)
        if norm is None:
            rejected_reasons["gagal_normalisasi_identitas"] = rejected_reasons.get("gagal_normalisasi_identitas", 0) + 1
            continue
        ok, reason = validate_record(norm)
        if not ok:
            key = reason or "tidak_valid"
            rejected_reasons[key] = rejected_reasons.get(key, 0) + 1
            continue
        valid_records.append(norm)

    deduped, dedup_stats = merge_and_deduplicate(valid_records)

    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    df_out = pd.DataFrame(deduped, columns=EXPORT_COLUMNS)
    df_out.to_csv(out_file, index=False, encoding="utf-8")

    report = {
        "sources_requested": sources,
        "source_raw_counts": source_raw_counts,
        "blocked_domains": fetcher.get_blocked_domains(),
        "total_raw": len(raw_items),
        "total_valid_before_dedup": len(valid_records),
        "total_rejected": len(raw_items) - len(valid_records),
        "rejected_reasons": rejected_reasons,
        **dedup_stats,
        "output_csv": str(out_file),
    }

    report_path = out_file.parent / "report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if publish:
        APP_SCRAPED_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_file, APP_SCRAPED_PATH)
        print(f"[+] Diterbitkan ke katalog aplikasi: {APP_SCRAPED_PATH}", flush=True)

    print(
        f"[+] Selesai! {report['unique_count']} laptop unik tersimpan di {out_file} "
        f"(overlap dihapus: {report['overlap_removed']}, ditolak: {report['total_rejected']}).",
        flush=True,
    )
    return report


def main():
    parser = argparse.ArgumentParser(description="Agregator katalog laptop LAPTOPEX")
    parser.add_argument(
        "--sources",
        default=DEFAULT_SOURCES_STR,
        help="Daftar sumber dipisah koma (pilihan: kliknklik,anugrahpratama,itgaleri,agres,legacy,public,external)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Batas maksimal item valid per sumber online (kosongkan untuk ambil semua)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Jeda minimal antar request ke domain yang sama (detik, default 1.0)",
    )
    parser.add_argument(
        "--max-errors",
        type=int,
        default=4,
        help="Batas error/timeout beruntun sebelum circuit breaker melewati domain (default 4)",
    )
    parser.add_argument(
        "--sequential",
        action="store_true",
        help="Jalankan sumber online satu per satu (non-paralel)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Abaikan cache lokal dan ambil ulang dari internet",
    )
    parser.add_argument(
        "--cache-only",
        action="store_true",
        help="Hanya olah halaman/CSV yang sudah ada di cache lokal tanpa request internet",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PATH),
        help="Path file CSV keluaran",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Salin hasil ke data/scraped/laptops_new.csv agar langsung terbaca oleh app.py",
    )
    args = parser.parse_args()

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    run_aggregation(
        sources=sources,
        limit=args.limit,
        delay_sec=args.delay,
        refresh=args.refresh,
        output_path=Path(args.output),
        publish=args.publish,
        max_errors=args.max_errors,
        sequential=args.sequential,
        cache_only=args.cache_only,
    )


if __name__ == "__main__":
    main()
