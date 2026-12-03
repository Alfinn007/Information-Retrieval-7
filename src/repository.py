import os
import re
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd
from src.config import (
    AGGREGATED_CSV_PATH,
    CATALOG_CSV_PATH,
    EURO_TO_IDR_RATE,
    LEGACY_CSV_PATH,
    SCRAPED_CSV_PATH,
)
from src.preprocessor import TextPreprocessor

STANDARD_COLUMNS = [
    'id', 'brand', 'name', 'category', 'display', 'cpu', 'ram',
    'storage', 'gpu', 'os', 'weight', 'price_idr'
]

SPEC_DEDUP_COLUMNS = [
    'brand', 'name', 'display', 'cpu', 'ram',
    'storage', 'gpu', 'os', 'weight', 'price_idr'
]


def _norm_cell(val) -> str:
    return re.sub(r'\s+', ' ', str(val or '').strip().lower())


def _read_standard_csv(filepath: Path) -> pd.DataFrame:
    """Baca CSV skema standar tanpa mengubah sel kosong menjadi 'nan'."""
    df = pd.read_csv(filepath, dtype=str, keep_default_na=False)
    for col in STANDARD_COLUMNS:
        if col not in df.columns:
            df[col] = "0" if col == "price_idr" else ""
    for col in df.columns:
        if col == "price_idr":
            continue
        df[col] = df[col].astype(str).str.strip()
    df["price_idr"] = pd.to_numeric(df["price_idr"], errors="coerce").fillna(0).astype(int)
    return df


class LaptopRepository:
    def __init__(self, euro_rate: float = EURO_TO_IDR_RATE):
        self.euro_rate = euro_rate
        self.df = pd.DataFrame()

    def _deduplicate_exact(self):
        if self.df.empty:
            return
        norm_df = pd.DataFrame({
            col: self.df[col].map(_norm_cell) if col != 'price_idr' else self.df[col].astype(int)
            for col in SPEC_DEDUP_COLUMNS
            if col in self.df.columns
        })
        keep_mask = ~norm_df.duplicated(keep='first')
        self.df = self.df.loc[keep_mask].reset_index(drop=True)

    def load_legacy_csv(self, filepath: Path):
        raw_df = pd.read_csv(filepath, encoding='latin1')
        standardized = pd.DataFrame({
            'id': raw_df['laptop_ID'].astype(str),
            'brand': raw_df['Company'].astype(str).str.strip(),
            'name': raw_df['Product'].astype(str).str.strip(),
            'category': raw_df['TypeName'].astype(str).str.strip(),
            'display': raw_df['Inches'].astype(str).str.strip() + " inch " + raw_df['ScreenResolution'].astype(str).str.strip(),
            'cpu': raw_df['Cpu'].astype(str).str.strip(),
            'ram': raw_df['Ram'].astype(str).str.strip(),
            'storage': raw_df['Memory'].astype(str).str.strip(),
            'gpu': raw_df['Gpu'].astype(str).str.strip(),
            'os': raw_df['OpSys'].astype(str).str.strip(),
            'weight': raw_df['Weight'].astype(str).str.strip(),
            'price_idr': (raw_df['Price_euros'] * self.euro_rate).astype(int)
        })
        self.df = pd.concat([self.df, standardized], ignore_index=True)
        self._deduplicate_exact()
        return self

    def append_scraped_csv(self, filepath: Path):
        if Path(filepath).exists():
            new_df = _read_standard_csv(Path(filepath))
            self.df = pd.concat([self.df, new_df], ignore_index=True)
            self._deduplicate_exact()
        return self

    def load_aggregated_csv(self, filepath: Path):
        """Muat katalog CSV hasil agregasi tanpa mengubah nilai kosong menjadi NaN."""
        agg_df = _read_standard_csv(Path(filepath))
        self.df = pd.concat([self.df, agg_df], ignore_index=True)
        self._deduplicate_exact()
        return self

    def load_catalog(self, filepath: Path = CATALOG_CSV_PATH):
        """Muat satu dataset katalog terpadu LAPTOPEX (7.373 dokumen unik)."""
        return self.load_aggregated_csv(filepath)

    def build_corpus(self, preprocessor: TextPreprocessor) -> pd.DataFrame:
        price_tier = self.df['price_idr'].apply(
            lambda p: "murah terjangkau entry" if p < 7500000 else ("menengah mid" if p <= 15000000 else "mahal sultan high end")
        )

        raw_docs = (
            self.df['brand'].astype(str) + " " + self.df['name'].astype(str) + " " + self.df['category'].astype(str) + " " +
            self.df['display'].astype(str) + " " + self.df['cpu'].astype(str) + " " + self.df['ram'].astype(str) + " " +
            self.df['storage'].astype(str) + " " + self.df['gpu'].astype(str) + " " + self.df['os'].astype(str) + " " +
            self.df['weight'].astype(str) + " " + price_tier
        )
        self.df['clean_document'] = raw_docs.apply(preprocessor.clean_text)
        return self.df


def load_repository_by_mode(mode: Optional[str] = None) -> Tuple[LaptopRepository, str, str]:
    """Muat katalog tunggal terpadu LAPTOPEX (default: 'unified', 7.373 dokumen unik)."""
    raw_mode = (mode if mode is not None else os.environ.get("DATA_MODE", "unified")).strip().lower()
    if raw_mode == "legacy":
        repo = LaptopRepository().load_legacy_csv(LEGACY_CSV_PATH)
        repo.append_scraped_csv(SCRAPED_CSV_PATH)
        note = f"Harga IDR adalah estimasi dari harga EUR dataset dengan kurs tetap 1 EUR = Rp{EURO_TO_IDR_RATE:,.0f}".replace(',', '.')
        return repo, "legacy", note

    if not CATALOG_CSV_PATH.exists():
        raise FileNotFoundError(
            f"File katalog terpadu tidak ditemukan: {CATALOG_CSV_PATH}. "
            "Jalankan dulu: python dataset_aggregator/run_aggregate.py"
        )
    repo = LaptopRepository().load_catalog(CATALOG_CSV_PATH)
    note = "Harga IDR berasal dari katalog terpadu LAPTOPEX (toko resmi Indonesia & referensi global terkonversi)"
    return repo, "unified", note
