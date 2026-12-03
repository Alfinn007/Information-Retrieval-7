"""Normalisasi judul & deskripsi produk mentah ke skema LaptopRecommenderEngine."""
import html as html_lib
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

KNOWN_BRANDS = [
    "Asus", "Lenovo", "Acer", "HP", "Dell", "MSI", "Apple",
    "Axioo", "Advan", "Zyrex", "Huawei", "Samsung", "LG",
    "Microsoft", "Toshiba", "Fujitsu", "Gigabyte", "Razer",
    "Infinix", "Tecno", "Chuwi", "Xiaomi", "Avita",
    "Medion", "Mediacom", "Google", "Vero", "Gateway", "Realme", "Honor",
    "Dynabook", "VAIO", "Panasonic", "Jumper", "Alurin", "PcCom",
    "SGIN", "Acemagic", "AXL", "Primebook", "Wings",
]

ACCESSORY_KEYWORDS = re.compile(
    r"\b(?:tas\s+laptop|backpack|sleeve|mouse|keyboard|headset|earphone|charger|adaptor|adapter|"
    r"baterai|battery|flashdisk|router|modem|printer|scanner|monitor|projector|proyektor|"
    r"toner|cartridge|casing|cooling\s*pad|stand\s+laptop|webcam|speaker|kabel|cable|"
    r"usb\s*hub|docking|sodimm|lcd\s+only|sparepart|antivirus|office\s+365|microsoft\s+365)\b",
    flags=re.I,
)

NON_LAPTOP_KEYWORDS = re.compile(
    r"\b(?:aio\s*pc|aio\b|all[\s-]*in[\s-]*one|mini\s*pc|desktop\s*pc|workstation\s*pc|smartwatch|printer|laserjet|ideacentre)\b",
    flags=re.I,
)

_BRAND_PATTERNS = [
    (brand, re.compile(rf"(?<![a-z0-9]){re.escape(brand.lower())}(?![a-z0-9])"))
    for brand in sorted(KNOWN_BRANDS, key=len, reverse=True)
]

_PROMO_NOISE_RX = re.compile(
    r"\b(?:garansi\s+resmi(?:\s+\d+\s*(?:thn|tahun))?|free\s+(?:tas|mouse|bag|sleeve|instal|office)|"
    r"bonus\s+(?:tas|mouse|office)|bnib|new\s+arrival|ready\s+stock|promo(?:\s+murah)?|"
    r"terbaru|harga\s+murah|spesifikasi,?\s*review|jual)\b",
    flags=re.I,
)

_CORE_SERIES_RX = re.compile(
    r"\b(?:macbook|thinkpad|thinkbook|ideapad|yoga|legion|loq|vostro|inspiron|latitude|xps|"
    r"precision|alienware|elitebook|probook|pavilion|spectre|envy|zbook|omen|victus|"
    r"zenbook|vivobook|tuf|rog|zephyrus|aspire|swift|nitro|predator|travelmate|"
    r"chromebook|surface|gram|matebook|katana|cyborg|thin|stealth|pongo|hype|workplus|workpro)\b",
    flags=re.I,
)


def _clean_invisible(text: Any) -> str:
    return re.sub(r"[\u200e\u200f\ufeff]+", "", str(text or ""))


def _strip_bonus_tail(desc: str) -> str:
    cleaned = html_lib.unescape(_clean_invisible(desc))
    cleaned = re.split(r"\bfree\s*:\s*|\bbonus\s*:\s*", cleaned, maxsplit=1, flags=re.I)[0]
    return re.sub(r"\s+", " ", cleaned).strip()


def _detect_brand(raw_name: str, brand_hint: str = "") -> str:
    name_l = _clean_invisible(raw_name).lower()
    hint_l = _clean_invisible(brand_hint).strip().lower()

    if "dynabook toshiba" in name_l or "dynabook toshiba" in hint_l:
        return "Toshiba"

    for brand, rx in _BRAND_PATTERNS:
        if rx.search(name_l):
            return brand
    if re.search(r"\balienware\b", name_l):
        return "Dell"

    for brand, rx in _BRAND_PATTERNS:
        if rx.search(hint_l):
            return brand
    if re.search(r"\balienware\b", hint_l):
        return "Dell"

    return ""


def _extract_cpu(text: str) -> str:
    t = re.sub(r"\s+", " ", _clean_invisible(text).replace("_", " ")).strip()

    # Apple M-series (M1..M5 + optional Pro/Max/Ultra)
    m_apple = re.search(r"\b(?:apple\s+)?(m[1-5](?:\s+(?:pro|max|ultra))?)\b", t, flags=re.I)
    if m_apple and re.search(r"\b(?:apple|macbook|macos)\b", t, flags=re.I):
        return f"Apple {m_apple.group(1).upper().replace('PRO', 'Pro').replace('MAX', 'Max').replace('ULTRA', 'Ultra')}"

    # Intel Core Ultra 5/7/9
    m_ultra = re.search(r"\b(?:intel\s+)?core\s+ultra\s+([579])(?:[\s-]+(\d{3}[a-z]{0,2}))?\b", t, flags=re.I)
    if m_ultra:
        sku = f" {m_ultra.group(2).upper()}" if m_ultra.group(2) else ""
        return f"Intel Core Ultra {m_ultra.group(1)}{sku}"

    # Intel Core i3/i5/i7/i9
    m_core_i = re.search(r"\b(?:intel\s+)?(?:core\s+)?(i[3579])(?:[\s-]+(\d{4,5}[a-z]{0,2}))?\b", t, flags=re.I)
    if m_core_i:
        sku = f" {m_core_i.group(2).upper()}" if m_core_i.group(2) else ""
        return f"Intel Core {m_core_i.group(1).lower()}{sku}"

    # Intel Core 3/5/7 (Core 100/200 series, e.g. CORE 5 120U)
    m_core_num = re.search(r"\b(?:intel\s+)?core\s+([357])[\s-]+(\d{3}[a-z]{1,2})\b", t, flags=re.I)
    if m_core_num:
        return f"Intel Core {m_core_num.group(1)} {m_core_num.group(2).upper()}"

    # AMD Ryzen 3/5/7/9 (+ optional SKU like 5625U / 7520U / 8845HS / AI 9 HX 370)
    m_ryzen = re.search(
        r"\b(?:amd\s+)?ryzen(?:\s+ai)?\s+([3579])(?:[\s-]+(?:hx\s+)?(\d{3,4}[a-z]{0,3}))?\b",
        t,
        flags=re.I,
    )
    if m_ryzen:
        sku = f" {m_ryzen.group(2).upper()}" if m_ryzen.group(2) else ""
        return f"AMD Ryzen {m_ryzen.group(1)}{sku}"

    # Qualcomm Snapdragon X
    m_snap = re.search(r"\bsnapdragon\s+x(?:\s+(elite|plus))?\b", t, flags=re.I)
    if m_snap:
        tier = f" {m_snap.group(1).title()}" if m_snap.group(1) else ""
        return f"Qualcomm Snapdragon X{tier}"

    # Intel Core M / Xeon
    m_core_m = re.search(r"\b(?:intel\s+)?core\s+m(?:[\s-]*([357][a-z0-9\-]*))?\b", t, flags=re.I)
    if m_core_m:
        sku = f" {m_core_m.group(1)}" if m_core_m.group(1) else ""
        return f"Intel Core M{sku}"

    m_xeon = re.search(r"\b(?:intel\s+)?xeon(?:\s+([a-z0-9\-]+))?\b", t, flags=re.I)
    if m_xeon:
        sku = f" {m_xeon.group(1).upper()}" if m_xeon.group(1) else ""
        return f"Intel Xeon{sku}"

    # Intel N-series / Celeron / Pentium
    m_cel = re.search(r"\b(?:intel\s+)?(celeron|pentium)(?:[\s-]+(n\d{3,4}|[a-z]?\d{4}[a-z]?))?\b", t, flags=re.I)
    if m_cel:
        sku = f" {m_cel.group(2).upper()}" if m_cel.group(2) else ""
        return f"Intel {m_cel.group(1).title()}{sku}"

    m_n = re.search(r"\b(?:intel\s+)?(?:processor\s+)?(n(?:100|150|200|305|4020|4120|4500|5030|5100|6000))\b", t, flags=re.I)
    if m_n:
        return f"Intel Processor {m_n.group(1).upper()}"

    # AMD Athlon & legacy A-series / E-series / FX
    m_ath = re.search(r"\b(?:amd\s+)?athlon(?:\s+(silver|gold))?(?:[\s-]+(\d{4}[a-z]{0,2}))?\b", t, flags=re.I)
    if m_ath:
        sku = f" {m_ath.group(2).upper()}" if m_ath.group(2) else ""
        return f"AMD Athlon{sku}"

    m_amd_leg = re.search(
        r"\bamd\s+((?:a(?:4|6|8|9|10|12)|e[12])(?:-series)?(?:\s+[a-z0-9\-]+)?|fx(?:\s+[a-z0-9\-]+)?)\b",
        t,
        flags=re.I,
    )
    if m_amd_leg:
        return f"AMD {m_amd_leg.group(1)}"

    # MediaTek (Chromebook / ARM)
    m_mt = re.search(
        r"\b(mediatek(?:\s+(?:mt\d+[a-z]?|kompanio(?:\s+\d+)?|helio\s+[a-z0-9]+))?|kompanio\s+\d+)\b",
        t,
        flags=re.I,
    )
    if m_mt:
        tok = m_mt.group(1)
        return tok if tok.lower().startswith("mediatek") else f"MediaTek {tok}"

    return ""


def _extract_ram(text: str) -> str:
    # Pola dual channel seperti 2x8GB atau 8GB+8GB -> 16GB
    m_dual = re.search(r"\b(\d)\s*[x×]\s*(4|8|16|32)\s*gb\b", text, flags=re.I)
    if m_dual:
        total = int(m_dual.group(1)) * int(m_dual.group(2))
        return f"{total}GB"

    m_sum = re.search(r"\b(4|8|16|32)\s*gb\s*\+\s*(4|8|16|32)\s*gb\b", text, flags=re.I)
    if m_sum:
        total = int(m_sum.group(1)) + int(m_sum.group(2))
        return f"{total}GB"

    # Abaikan kapasitas VRAM GPU agar "RTX 4060 8GB" tidak terbaca sebagai RAM 8GB
    text_no_vram = re.sub(
        r"\b(?:rtx|gtx|rx|arc)\s*\d{3,4}(?:\s*(?:ti|super|xt|m))?\s*(?:[-/]?\s*)?(?:4|6|8|12|16)\s*gb\b",
        " ",
        text,
        flags=re.I,
    )
    m_exp = re.search(r"\bram\s*[:\-]?\s*(4|6|8|12|16|24|32|48|64|96|128)\s*gb\b", text_no_vram, flags=re.I)
    if m_exp:
        return f"{int(m_exp.group(1))}GB"

    m_bare = re.search(r"\b(4|6|8|12|16|24|32|48|64|96|128)\s*gb\b(?!\s*(?:ssd|hdd|nvme|emmc|flash))", text_no_vram, flags=re.I)
    if m_bare:
        return f"{int(m_bare.group(1))}GB"

    return ""


def _fmt_cap(num_str: str, unit: str) -> str:
    u = unit.upper()
    num = float(num_str.replace(",", "."))
    if num.is_integer():
        return f"{int(num)}{u}"
    return f"{num:g}{u}"


def _extract_storage(text: str) -> str:
    # Pecah total kapasitas bila diikuti rincian dalam kurung agar tidak terhitung ganda
    superseded_caps = set()

    def _unwrap_paren(m: re.Match) -> str:
        superseded_caps.add(_fmt_cap(m.group(1), m.group(2)))
        return m.group(3)

    text = re.sub(
        r"(?:\bhdd\s+)?\b(\d+(?:[.,]\d+)?)\s*(tb|gb)(?:\s+(?:ssd|hdd|storage))?\s*\(([^)]*(?:ssd|emmc|hdd|nvme|flash)[^)]*)\)",
        _unwrap_paren,
        text,
        flags=re.I,
    )
    parts: List[str] = []
    consumed_spans: List[Tuple[int, int]] = []

    def _overlaps(span: Tuple[int, int]) -> bool:
        return any(not (span[1] <= s or span[0] >= e) for s, e in consumed_spans)

    # 1. SSD eksplisit (tangani juga label toko seperti "HDD 1TB SSD NVME")
    ssd_rx = re.compile(
        r"(?:\bhdd\s+)?\b(\d+(?:[.,]\d+)?)\s*(tb|gb)\s*(?:ssd|nvme|m\.2|pcie|gen\s*[345])(?:\s+(?:ssd|nvme))?",
        flags=re.I,
    )
    for m in ssd_rx.finditer(text):
        cap = _fmt_cap(m.group(1), m.group(2))
        if cap in superseded_caps:
            consumed_spans.append(m.span())
            continue
        item = f"{cap} SSD"
        if item not in parts:
            parts.append(item)
        consumed_spans.append(m.span())

    # 2. HDD eksplisit (hanya jika tidak diikuti SSD/NVMe)
    hdd_rx = re.compile(
        r"\b(\d+(?:[.,]\d+)?)\s*(tb|gb)\s*(?:hdd|hard\s*disk|mechanical\s+hard\s+drive|sata)(?!\s*(?:ssd|nvme))\b",
        flags=re.I,
    )
    for m in hdd_rx.finditer(text):
        if _overlaps(m.span()):
            continue
        cap = _fmt_cap(m.group(1), m.group(2))
        item = f"{cap} HDD"
        if item not in parts:
            parts.append(item)
        consumed_spans.append(m.span())

    # 3. Hybrid / SSHD
    hybrid_rx = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(tb|gb)\s*(?:hybrid|sshd)\b", flags=re.I)
    for m in hybrid_rx.finditer(text):
        if _overlaps(m.span()):
            continue
        cap = _fmt_cap(m.group(1), m.group(2))
        item = f"{cap} Hybrid"
        if item not in parts:
            parts.append(item)
        consumed_spans.append(m.span())

    # 4. Flash / eMMC / UFS
    flash_rx = re.compile(
        r"\b(\d+(?:[.,]\d+)?)\s*(gb)\s*(?:emmc|flash(?:\s+(?:storage|memory))?|ufs)\b",
        flags=re.I,
    )
    for m in flash_rx.finditer(text):
        if _overlaps(m.span()):
            continue
        cap = _fmt_cap(m.group(1), m.group(2))
        item = f"{cap} Flash Storage"
        if item not in parts:
            parts.append(item)
        consumed_spans.append(m.span())

    # 4. Fallback kapasitas standar modern tanpa label SSD (mis. "16GB 512GB" atau "24GB 1TB")
    if not parts:
        bare_rx = re.compile(r"\b(128|256|500|512)\s*(gb)\b|\b([124])\s*(tb)\b", flags=re.I)
        for m in bare_rx.finditer(text):
            if m.group(1):
                cap = f"{m.group(1)}GB"
            else:
                cap = f"{m.group(3)}TB"
            item = f"{cap} SSD"
            if item not in parts:
                parts.append(item)
            break

    return " + ".join(parts)


def _extract_gpu(text: str, cpu: str) -> str:
    m_nv = re.search(
        r"\b(?:nvidia\s+)?(?:geforce\s+)?((?:rtx|gtx)\s*\d{3,4}(?:\s*(?:ti|super|max-q))?|mx\s*\d{3})\b",
        text,
        flags=re.I,
    )
    if m_nv:
        model = re.sub(r"\s+", " ", m_nv.group(1).upper()).replace("TI", "Ti").replace("SUPER", "Super")
        model = re.sub(r"\b(RTX|GTX|RX|MX)\s*(\d)", r"\1 \2", model)
        return f"Nvidia GeForce {model}"

    m_quadro = re.search(r"\b(?:nvidia\s+)?(quadro\s*[a-z]?\d{3,4}m?)\b", text, flags=re.I)
    if m_quadro:
        return f"Nvidia {m_quadro.group(1).title()}"

    m_rx = re.search(r"\b(?:amd\s+)?(?:radeon\s+)?(rx\s*\d{3,4}(?:\s*(?:xt|m|s))?)\b", text, flags=re.I)
    if m_rx:
        model = re.sub(r"\bRX\s*(\d)", r"RX \1", m_rx.group(1).upper())
        return f"AMD Radeon {model}"

    m_arc = re.search(r"\b(?:intel\s+)?(arc\s*(?:a\d{3}m?|graphics))\b", text, flags=re.I)
    if m_arc:
        return f"Intel {m_arc.group(1).title()}"

    if re.search(r"\biris\s*xe\b", text, flags=re.I):
        return "Intel Iris Xe Graphics"
    if re.search(r"\buhd\s+graphics\b", text, flags=re.I):
        return "Intel UHD Graphics"

    if cpu.startswith("Apple"):
        return "Apple Integrated GPU"
    if cpu.startswith("AMD"):
        return "AMD Radeon Graphics"
    if cpu.startswith("Intel"):
        return "Intel Integrated Graphics"
    return ""


def _extract_display(text: str) -> str:
    # Ukuran layar harus di depan (mis. 14.0WUXGA, 14.0", 14 Inch, 15.6 FHD)
    m_in = re.search(
        r"\b(1[0-8](?:[.,]\d)?)\s*(?:\"|inch|inci|in\b|(?=[a-z]*(?:fhd|hd|wuxga|uxga|wqhd|qhd|uhd|4k|oled|ips|retina)))",
        text,
        flags=re.I,
    )
    if not m_in:
        # Pola Apple "MACBOOK AIR 13 M5" atau "MACBOOK PRO 14"
        m_mac = re.search(r"\bmacbook(?:\s+(?:air|pro))?\s+(1[3-6])\b", text, flags=re.I)
        inch_val = f"{m_mac.group(1)}.0" if m_mac else ""
    else:
        val = float(m_in.group(1).replace(",", "."))
        inch_val = f"{val:g}" if 10.0 <= val <= 18.5 else ""

    tags: List[str] = []
    if re.search(r"\btouch\s*screen\b", text, flags=re.I):
        tags.append("Touchscreen")
    if re.search(r"\bips\b", text, flags=re.I):
        tags.append("IPS Panel")
    if re.search(r"\boled\b", text, flags=re.I):
        tags.append("OLED")

    if re.search(r"(?<![a-z])4k\b|3840x2160|(?<![a-z])uhd\b(?!\s+graphics)", text, flags=re.I):
        tags.append("4K Ultra HD 3840x2160")
    elif re.search(r"(?<![a-z])wuxga\b|1920x1200", text, flags=re.I):
        tags.append("WUXGA 1920x1200")
    elif re.search(r"(?<![a-z])fhd\b|full\s*hd|1920x1080", text, flags=re.I):
        tags.append("Full HD 1920x1080")
    elif re.search(r"\b2\.8k\b|(?<![a-z])wqxga\b|2560x1600", text, flags=re.I):
        tags.append("WQXGA 2560x1600")
    elif re.search(r"(?<![a-z])retina\b", text, flags=re.I):
        tags.append("Retina Display")

    m_hz = re.search(r"\b(90|120|144|165|240|300|360)\s*hz\b", text, flags=re.I)
    if m_hz:
        tags.append(f"{m_hz.group(1)}Hz")

    if not inch_val:
        return ""
    if tags:
        return f"{inch_val} inch {' '.join(tags)}"
    return f"{inch_val} inch"


def _extract_os(text: str, brand: str) -> str:
    if brand == "Apple" or re.search(r"\bmac\s*os\b", text, flags=re.I):
        return "macOS"
    if re.search(r"\b(?:win(?:dows)?\s*11|w11)\b", text, flags=re.I):
        return "Windows 11"
    if re.search(r"\b(?:win(?:dows)?\s*10|w10)\b", text, flags=re.I):
        return "Windows 10"
    if re.search(r"\bchrome\s*os\b|\bchromebook\b", text, flags=re.I):
        return "Chrome OS"
    if re.search(r"\b(?:ubuntu|linux)\b", text, flags=re.I):
        return "Linux"
    if re.search(r"\b(?:free\s*dos|no\s*os|non\s*os|tanpa\s*os|\bdos\b)\b", text, flags=re.I):
        return "No OS"
    return "Windows 11" if re.search(r"\bohs\b", text, flags=re.I) else ""


def _extract_weight(text: str, weight_hint: str = "") -> str:
    for src in (weight_hint, text):
        if not src:
            continue
        cleaned = _clean_invisible(src)
        m_kg = re.search(r"\b(\d+(?:[.,]\d{1,2})?)\s*kg\b", cleaned, flags=re.I)
        if m_kg:
            val = round(float(m_kg.group(1).replace(",", ".")), 2)
            if 0.4 <= val <= 6.0:
                return f"{val:g}kg"
        m_lb = re.search(r"\b(\d+(?:[.,]\d{1,2})?)\s*(?:lbs?|pounds?)\b", cleaned, flags=re.I)
        if m_lb:
            val = round(float(m_lb.group(1).replace(",", ".")) * 0.453592, 2)
            if 0.4 <= val <= 6.0:
                return f"{val:g}kg"
    return ""


def _classify_category(text: str, gpu: str, display: str, weight: str, category_hint: str = "") -> str:
    full = f"{text} {category_hint}".lower()
    if re.search(r"\b(?:2\s*in\s*1|2in1|convertible|flip|yoga|x360)\b", full):
        return "2 in 1 Convertible"
    if re.search(r"\b(?:workstation|quadro|precision|zbook|thinkpad\s+p\d+)\b", full) or "quadro" in gpu.lower():
        return "Workstation"
    if re.search(r"\b(?:gaming|rog|tuf|legion|loq|nitro|predator|victus|omen|katana|cyborg|alienware|pongo)\b", full) or re.search(r"\b(?:rtx|gtx|rx\s*\d{3,4})\b", gpu.lower()):
        return "Gaming"
    w_num = float(weight[:-2]) if weight.endswith("kg") else None
    if re.search(r"\b(?:ultrabook|macbook|zenbook|swift|xps|spectre|gram|matebook|surface|thin)\b", full) or (w_num is not None and w_num <= 1.45):
        return "Ultrabook"
    return "Notebook"


def _clean_model_name(raw_name: str, brand: str) -> str:
    name = html_lib.unescape(_clean_invisible(raw_name)).strip()
    name = _PROMO_NOISE_RX.sub(" ", name)
    if brand:
        name = re.sub(rf"^\s*{re.escape(brand)}\b[\s\-:/]*", "", name, flags=re.I)
    # Potong bagian kurung/spesifikasi panjang agar nama model lebih bersih
    head = re.split(r"\s+\(", name, maxsplit=1)[0]
    head = re.sub(r"\b(?:core\s+(?:ultra\s+)?[i3579].*|ryzen\s+[3579].*|celeron.*|pentium.*|\d+gb.*|\d+tb.*|rtx.*|gtx.*|w1[01].*|win\s*1[01].*)", "", head, flags=re.I)
    head = re.sub(r"\s*[-–/]\s*[A-Z0-9.]{5,}\s*$", "", head)
    head = re.sub(r"\s+", " ", head).strip(" -–/,.")
    if len(head) >= 3:
        return head.title() if head.isupper() else head
    fallback = re.sub(r"\s+", " ", name).strip(" -–/,.")
    return fallback[:80]


_ALLOWED_EXACT_CATEGORIES = {
    "Notebook", "Gaming", "Ultrabook", "2 in 1 Convertible", "Workstation", "Netbook"
}
_VALID_RAM_SIZES = {2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128}


def _normalize_cpu_hint(cpu_hint: Any, combined: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(cpu_hint)).strip()
    if not hint or hint.lower() in {"nan", "none", "unknown"}:
        return _extract_cpu(combined)
    looks_noisy = ("_" in hint) or bool(re.match(r"^\d+(?:\.\d+)?\s*ghz\b", hint, flags=re.I))
    if looks_noisy:
        parsed = _extract_cpu(hint)
        if parsed:
            return parsed
        fallback = _extract_cpu(combined)
        if fallback:
            return fallback
        cleaned = re.sub(r"^\d+(?:\.\d+)?\s*ghz\s+", "", hint.replace("_", " "), flags=re.I).strip()
        return "" if cleaned.lower() in {"", "intel mobile cpu"} else cleaned
    return hint


def _normalize_ram_hint(ram_hint: Any, combined: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(ram_hint)).strip()
    if hint and hint.lower() not in {"nan", "none"}:
        m_num = re.fullmatch(r"(\d+(?:\.0+)?)", hint)
        if m_num:
            val = int(float(m_num.group(1)))
            if val in _VALID_RAM_SIZES:
                return f"{val}GB"
        m_explicit = re.search(r"\b(2|4|6|8|12|16|24|32|48|64|96|128)\s*gb\b", hint, flags=re.I)
        if m_explicit:
            return f"{int(m_explicit.group(1))}GB"
        parsed = _extract_ram(hint)
        if parsed:
            return parsed
    return _extract_ram(combined)


def _normalize_storage_hint(storage_hint: Any, combined: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(storage_hint)).strip()
    if hint and hint.lower() not in {"nan", "none"}:
        parsed = _extract_storage(hint)
        if parsed:
            return parsed
        m_bare = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(tb|gb)", hint, flags=re.I)
        if m_bare:
            return f"{_fmt_cap(m_bare.group(1), m_bare.group(2))} SSD"
    return _extract_storage(combined)


def _normalize_gpu_hint(gpu_hint: Any, combined: str, cpu: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(gpu_hint)).strip()
    if not hint or hint.lower() in {"nan", "none", "integrated", "no", "unknown", "shared", "integrated graphics"}:
        return _extract_gpu(combined, cpu)
    hint = re.sub(
        r"\b(RTX|GTX|RX|MX)\s*(\d)",
        lambda m: f"{m.group(1).upper()} {m.group(2)}",
        hint,
        flags=re.I,
    )
    if re.match(r"^(?:RTX|GTX|RX|MX)\s*\d", hint, flags=re.I):
        extracted = _extract_gpu(hint, cpu)
        if extracted:
            return extracted
    return hint


def _normalize_display_hint(display_hint: Any, combined: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(display_hint)).strip()
    if hint and hint.lower() not in {"nan", "none"}:
        hint = re.sub(r"\binches\b", "inch", hint, flags=re.I)
        hint = re.sub(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", r"\1x\2", hint)
        m_start = re.match(r"^(\d+(?:[.,]\d+)?)\s*inch\b(.*)$", hint, flags=re.I)
        if m_start:
            val = float(m_start.group(1).replace(",", "."))
            if 10.0 <= val <= 18.5:
                tail = re.sub(r"\s+", " ", m_start.group(2)).strip()
                return f"{val:g} inch {tail}".strip()
        parsed = _extract_display(f"{hint} {combined}")
        if parsed:
            return parsed
    return _extract_display(combined)


def _normalize_os_hint(os_hint: Any, combined: str, brand: str) -> str:
    hint = re.sub(r"\s+", " ", _clean_invisible(os_hint)).strip()
    if hint and hint.lower() not in {"nan", "none", "unknown"}:
        low = hint.lower()
        if "mac os" in low or "macos" in low or low == "mac":
            return "macOS"
        if re.search(r"\bwin(?:dows)?\s*11\b", low):
            return "Windows 11"
        if re.search(r"\bwin(?:dows)?\s*10\b", low):
            return "Windows 10"
        if "chrome" in low:
            return "Chrome OS"
        if "linux" in low or "ubuntu" in low:
            return "Linux"
        if re.search(r"\b(?:no\s*os|dos|free\s*dos|non\s*os)\b", low):
            return "No OS"
        return hint
    return _extract_os(combined, brand)


def normalize_raw_item(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Konversi satu item mentah hasil scrape/CSV ke skema terstandar."""
    raw_name = html_lib.unescape(_clean_invisible(raw.get("raw_name", ""))).strip()
    if not raw_name:
        return None
    raw_desc = _strip_bonus_tail(_clean_invisible(raw.get("raw_description", "")))
    combined = f"{raw_name} {raw_desc}".strip()

    brand_hint = _clean_invisible(raw.get("brand_hint", ""))
    brand = _detect_brand(raw_name, brand_hint)
    if not brand:
        return None

    cpu = _normalize_cpu_hint(raw.get("cpu_hint", ""), combined)
    ram = _normalize_ram_hint(raw.get("ram_hint", ""), combined)
    storage = _normalize_storage_hint(raw.get("storage_hint", ""), combined)
    gpu = _normalize_gpu_hint(raw.get("gpu_hint", ""), combined, cpu)
    display = _normalize_display_hint(raw.get("display_hint", ""), combined)
    os_name = _normalize_os_hint(raw.get("os_hint", ""), combined, brand)
    weight = _extract_weight(combined, _clean_invisible(raw.get("weight_hint", "")))

    exact_cat = _clean_invisible(raw.get("category_hint_exact", "")).strip()
    if exact_cat in _ALLOWED_EXACT_CATEGORIES:
        category = exact_cat
    else:
        category = _classify_category(
            combined, gpu, display, weight, _clean_invisible(raw.get("category_hint", ""))
        )
    name = _clean_model_name(raw_name, brand)

    try:
        price_idr = int(round(float(raw.get("price_idr") or 0)))
    except (TypeError, ValueError):
        price_idr = 0

    return {
        "id": str(raw.get("id") or ""),
        "brand": brand,
        "name": name,
        "raw_name": raw_name,
        "category": category,
        "display": display,
        "cpu": cpu,
        "ram": ram,
        "storage": storage,
        "gpu": gpu,
        "os": os_name,
        "weight": weight,
        "price_idr": price_idr,
        "url": str(raw.get("url") or ""),
        "source": str(raw.get("source") or ""),
        "price_source": str(raw.get("price_source") or "toko_indonesia"),
        "updated_at": str(raw.get("updated_at") or date.today().isoformat()),
    }
