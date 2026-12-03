"""
Sumber tunggal definisi alias intent dan helper kata negasi
untuk memastikan konsistensi antara parser constraint dan query expander.
"""

INTENT_SYNONYMS = {
    "murah": [
        "murah", "terjangkau", "budget", "hemat", "murmer", "ekonomis",
        "low end", "entry level", "harga bersahabat", "harga miring", "pas kantong",
        "ramah kantong", "kantong pelajar", "kantong mahasiswa", "low budget", "minimalis"
    ],
    "menengah": [
        "menengah", "mid range", "midrange", "harga standar", "kelas menengah", "seimbang"
    ],
    "mahal": [
        "mahal", "premium", "sultan", "high end", "flagship", "kelas atas", "mewah", "eksklusif"
    ],
    "gaming": [
        "gaming", "game", "gamer", "ngegame", "main game", "esport", "e-sport",
        "valorant", "dota", "dota 2", "pubg", "fortnite", "battlefield", "free fire",
        "mobile legends", "roblox", "minecraft", "genshin", "genshin impact",
        "pes", "fifa", "ea fc", "efootball", "gta", "gta v", "cyberpunk",
        "elden ring", "wukong", "cs2", "csgo", "apex", "overwatch", "warzone",
        "tekken", "honkai", "point blank", "emulator", "bluestacks"
    ],
    "edit video": [
        "edit video", "video edit", "editing video", "ngedit video", "ngedit",
        "untuk edit", "buat edit", "bisa edit", "laptop edit", "render",
        "rendering", "animasi", "3d", "premiere", "premiere pro", "after effects",
        "blender", "davinci", "davinci resolve", "capcut", "filmora", "vegas pro",
        "final cut", "youtuber", "konten kreator", "content creator",
        "streaming", "livestream", "live stream", "obs", "vlog", "vtuber"
    ],
    "desain": [
        "desain", "design", "edit foto", "editing", "editor", "kreatif",
        "grafis", "desain grafis", "dkv", "desain komunikasi visual", "desain interior",
        "photoshop", "illustrator", "lightroom", "coreldraw", "figma", "canva",
        "affinity", "krita", "clip studio", "autocad", "sketchup", "solidworks",
        "revit", "archicad", "lumion", "enscape", "cinema 4d", "3ds max", "maya",
        "arsitek", "arsitektur", "ilustrasi", "lukis", "menggambar", "gambar"
    ],
    "coding": [
        "coding", "ngoding", "programmer", "programming", "pemrograman", "program",
        "developer", "software engineer", "web dev", "backend", "frontend", "fullstack",
        "data science", "data analyst", "data engineer", "big data",
        "machine learning", "deep learning", "artificial intelligence", "kecerdasan buatan",
        "pytorch", "tensorflow", "jupyter", "python", "android studio", "flutter",
        "react native", "vscode", "docker", "kubernetes", "virtualisasi", "vmware",
        "virtualbox", "cyber security", "kali linux", "pentest", "game dev",
        "unity", "unreal engine", "informatika", "teknik informatika",
        "ilmu komputer", "sistem informasi", "rekayasa perangkat lunak"
    ],
    "kuliah": [
        "kuliah", "perkuliahan", "mahasiswa", "kampus", "skripsi", "skripsian",
        "tesis", "disertasi", "anak kuliahan", "anak kuliah", "makalah",
        "jurnal", "mendeley", "spss", "stata", "smartpls"
    ],
    "pelajar": [
        "pelajar", "sekolah", "siswa", "anak sekolah", "belajar", "pembelajaran",
        "online class", "daring", "tugas", "tugas sekolah", "bimbel", "smp", "sma", "smk"
    ],
    "kantor": [
        "kantor", "kantoran", "office", "kerja", "pekerjaan", "karyawan", "wfh",
        "kerja remote", "freelance", "dokumen", "ms word", "microsoft office",
        "excel", "presentasi", "powerpoint", "admin", "administrasi", "akuntansi",
        "perpajakan", "kasir", "umkm", "admin olshop", "toko online",
        "rapat", "meeting", "zoom", "google meet", "webinar", "mengetik", "ngetik"
    ],
    "kencang": [
        "kencang", "cepat", "performa", "performa tinggi", "bertenaga",
        "powerful", "ngebut", "gak lemot", "tidak lemot", "anti lemot",
        "gak ngelag", "anti ngelag", "responsif", "high performance",
        "spek tinggi", "spek dewa", "spesifikasi tinggi", "gahar", "kenceng", "lancar"
    ],
    "ringan": [
        "ringan", "teringan", "enteng", "tipis", "portabel", "portable", "travel",
        "traveling", "bepergian", "pergi", "dinas", "luar kota", "mudah dibawa",
        "praktis", "compact", "kompak", "slim", "mobilitas", "ringkas", "kerja mobile"
    ],
}

# Intent yang memicu asumsi/kebutuhan hardware pada parser
GAMING_ALIASES = INTENT_SYNONYMS["gaming"]
CREATOR_ALIASES = sorted(set(INTENT_SYNONYMS["edit video"] + [
    "autocad", "sketchup", "solidworks", "revit", "archicad", "lumion", "enscape",
    "cinema 4d", "3ds max", "maya", "arsitek", "arsitektur", "workstation",
    "desain grafis", "dkv", "photoshop", "illustrator", "lightroom", "3d"
]))
CODING_ALIASES = INTENT_SYNONYMS["coding"]
LIGHTWEIGHT_ALIASES = INTENT_SYNONYMS["ringan"]
CHEAP_ALIASES = [a for a in INTENT_SYNONYMS["murah"] if a != "budget"]

NEGATION_WORDS = (
    "bukan", "nggak", "enggak", "gak", "ga", "tidak", "tak",
    "tanpa", "jangan", "anti", "non", "no"
)
