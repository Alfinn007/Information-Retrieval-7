from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
LEGACY_CSV_PATH = BASE_DIR / "data" / "raw" / "laptop_price.csv"
SCRAPED_CSV_PATH = BASE_DIR / "data" / "scraped" / "laptops_new.csv"
AGGREGATED_CSV_PATH = BASE_DIR / "dataset_aggregator" / "output" / "laptops_aggregated.csv"
CATALOG_CSV_PATH = AGGREGATED_CSV_PATH
DICT_JSON_PATH = BASE_DIR / "data" / "dictionary" / "expansion_dict.json"

EURO_TO_IDR_RATE = 17000

STOPWORDS_ID = {
    "laptop", "yang", "untuk", "buat", "dengan", "cari", "carikan", "dan", "atau",
    "rekomendasi", "kebutuhan", "tolong", "bagus", "cocok", "banget", "sekali",
    "punya", "ada", "kapasitas", "ukuran", "ukur", "storage", "penyimpanan", "memori", "ram",
    "harga", "harganya", "dong", "nih", "deh", "ya", "yah", "sih", "lah", "kan",
    "aja", "saja", "kok", "plis", "please", "saya", "aku", "gue", "gw", "kami", "kita",
    "mau", "ingin", "pengen", "butuh", "perlu", "cariin", "kasih", "tampilkan", "tampil",
    "rekomendasikan", "pilihkan", "pilih", "di", "ke", "dari", "pada", "pakai", "pake",
    "memiliki", "milik", "guna", "tapi", "tetapi", "namun", "kalau", "kalo",
}

# Token teknis, merek, seri produk, dan istilah hardware Inggris yang dilindungi dari stemming
PROTECTED_TECH_TOKENS = {
    # Merek katalog (38 merek)
    "acemagic", "acer", "advan", "alienware", "alurin", "apple", "asus", "axioo", "axl",
    "chuwi", "dell", "fujitsu", "gateway", "gigabyte", "google", "hp", "huawei", "infinix",
    "jumper", "lenovo", "lg", "mediacom", "medion", "microsoft", "msi", "panasonic", "pccom",
    "primebook", "razer", "realme", "samsung", "sgin", "tecno", "toshiba", "vaio", "vero",
    "wings", "xiaomi", "zyrex",
    # Keluarga seri & sub-model produk
    "macbook", "thinkpad", "ideapad", "thinkbook", "yoga", "legion", "loq", "xps", "inspiron",
    "latitude", "precision", "vostro", "elitebook", "probook", "pavilion", "spectre", "envy",
    "zbook", "omen", "victus", "zenbook", "vivobook", "expertbook", "rog", "tuf", "aspire",
    "swift", "nitro", "predator", "chromebook", "surface", "gram", "cyborg", "katana", "aorus",
    "stealth", "strix", "zephyrus", "blade", "carbon", "studio", "folio", "flip", "mini",
    "plus", "ultra", "air", "pro", "max", "edge", "book", "titan", "raider", "modern",
    "prestige", "creator", "travelmate", "extensa", "proart", "workplus", "mybook",
    # Istilah hardware, OS, layar, dan kategori Inggris
    "intel", "core", "ryzen", "celeron", "pentium", "xeon", "atom", "athlon", "radeon",
    "geforce", "quadro", "iris", "nvidia", "windows", "macos", "linux", "ubuntu", "chrome",
    "chromeos", "freedos", "android", "notebook", "ultrabook", "netbook", "workstation",
    "convertible", "gaming", "gamer", "game", "touchscreen", "touch", "screen", "retina",
    "oled", "amoled", "wuxga", "wxga", "wqxga", "srgb", "panel", "display", "inch", "storage",
    "flash", "hybrid", "nvme", "pcie", "sata", "emmc", "graphics", "integrated", "dedicated",
    "series", "silver", "gold", "black", "grey", "gray", "white", "blue", "pink", "green",
    "ddr", "lpddr", "ghz", "mhz", "wifi", "bluetooth", "backlit", "fingerprint", "stylus",
    # Tag tingkat harga & istilah kanonik korpus
    "murah", "terjangkau", "entry", "menengah", "mid", "mahal", "sultan", "high", "end",
    "budget", "premium", "flagship", "portable", "compact", "slim", "lightweight",
    "editing", "editor", "render", "rendering", "streaming", "livestream", "coding",
    "programming", "programmer", "developer", "multitasking", "design", "office",
}

TECH_NORMALIZATION_RULES = {
    r'\bcore\s*i(\d)\b': r'i\1',
    r'\bryzen\s*(\d)\b': r'ryzen\1',
    r'\b(gtx|rtx)\s*(\d{3,4}(?:ti)?)\b': r'\1 \2',
    r'\b(\d+)\s*gb\b': r'\1gb',
    r'\b(\d+)(?:\.0)?\s*tb\b': r'\1tb',
    r'\bfull\s*hd\b': 'fhd 1920x1080',
    r'\bflash storage\b': 'ssd',
    r'(\d+(?:[.,]\d+)?)\s*(?:inch|inci|")': r'\1 inch'
}
