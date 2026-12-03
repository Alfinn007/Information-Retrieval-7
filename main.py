import pandas as pd
from src.config import DICT_JSON_PATH
from src.preprocessor import TextPreprocessor
from src.repository import load_repository_by_mode
from src.expander import QueryExpander
from src.engine import LaptopRecommenderEngine

pd.set_option('display.max_rows', None)
pd.set_option('display.max_columns', None)
pd.set_option('display.width', 1000)


def main():
    preprocessor = TextPreprocessor()
    expander = QueryExpander(DICT_JSON_PATH)
    repo, data_mode, price_note = load_repository_by_mode()
    engine = LaptopRecommenderEngine(repo, preprocessor, expander)
    engine.fit_index()

    JUMLAH_LIST = 30

    print("=" * 65)
    print("   SISTEM REKOMENDASI LAPTOP - QUERY EXPANSION & TF-IDF")
    print(f"   Mode Dataset : {data_mode} ({len(repo.df)} dokumen)")
    print(f"   Info Harga   : {price_note}")
    print("   Ketik 'exit' untuk keluar dari program")
    print("=" * 65)

    while True:
        user_query = input("\nMasukkan pencarian laptop: ").strip()
        if user_query.lower() in ['exit', 'keluar', 'quit']:
            print("Terima kasih telah menggunakan sistem rekomendasi laptop!")
            break
        if not user_query:
            continue

        search_out = engine.search(user_query, top_n=JUMLAH_LIST, use_expansion=True)
        hasil_relevan = search_out.results

        print(f"\n[+] Query Pengguna       : {user_query}")
        print(f"[+] Query Asli (Cleaned) : {preprocessor.clean_text(user_query) or '-'}")
        print(f"[+] Filter Terdeteksi    : {search_out.constraints.describe()}")
        print(f"[+] Hasil Query Expansion: {search_out.expanded_query}")

        if hasil_relevan.empty:
            print("\n[!] Maaf, tidak ditemukan laptop yang cocok dengan syarat pencarian tersebut.")
            continue

        kolom_tampil = ['brand', 'name', 'category', 'cpu', 'ram', 'storage', 'gpu', 'weight', 'price_idr', 'score']
        tabel_tampil = hasil_relevan[kolom_tampil].copy()
        tabel_tampil.index = range(1, len(tabel_tampil) + 1)
        tabel_tampil.index.name = 'Rank'

        tabel_tampil['price_idr'] = tabel_tampil['price_idr'].apply(lambda x: f"Rp{x:,.0f}".replace(',', '.'))

        print(f"\n--- DAFTAR REKOMENDASI LAPTOP (Menampilkan {len(tabel_tampil)} dari {search_out.total_candidates} Kandidat Cocok) ---")
        print(tabel_tampil.to_string())


if __name__ == "__main__":
    main()
