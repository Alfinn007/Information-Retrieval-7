"""Adapter katalog publik agres.id (via products-sitemap.xml & JSON-LD)."""
import re
from typing import Dict, List, Optional
from urllib.parse import urlparse

from dataset_aggregator.fetcher import (
    PoliteFetcher,
    extract_breadcrumb_names,
    extract_json_ld_nodes,
    extract_product_price_idr,
)

SITEMAP_URL = "https://agres.id/products-sitemap.xml"

_LAPTOP_URL_HINTS = re.compile(
    r"(?:laptop|notebook|macbook|thinkpad|ideapad|yoga|legion|loq|vivobook|zenbook|"
    r"tuf|rog|zephyrus|aspire|swift|nitro|predator|victus|omen|pavilion|elitebook|probook|envy|spectre|"
    r"inspiron|latitude|xps|vostro|matebook|pongo|hype|workplus|chromebook|expertbook|travelmate|extensa|"
    r"modern-1\d|prestige-1\d|stealth-1\d|katana|cyborg|thin-1\d|thin-a1\d|thin-gf|pulse-1\d|raider|vector|titan|"
    r"surface-laptop|gram-1\d|thinkbook|aerobook|mybook|l-book|d-tech|kintamani|soulmate|"
    r"-(?:13|14|15|16|17|133|140|145|153|156|160)(?:fhd|wuxga|oled|qhd|uhd|hd|ips|-))",
    flags=re.I,
)
_EXCLUDE_URL_HINTS = re.compile(
    r"(?:-aio-|/aio-|all-in-one|mini-pc|desktop|tower|workstation|server|"
    r"laserjet|deskjet|inkjet|officejet|ecotank|pixma|toner|cartridge|ink-|drum-|ribbon|"
    r"smartwatch|watch-|gt\d|band-|buds|tablet|ipad|tab-|phone|smartphone|"
    r"projector|proyektor|cctv|ups-|switch-|access-point|nas-|vga-|power-supply|liquid-cooler|water-cooler|"
    r"mouse|keyboard|headset|earphone|earbud|monitor|printer|scanner|router|modem|"
    r"bag|backpack|sleeve|charger|adapter|adaptor|cable|kabel|webcam|speaker|mic(?:rophone)?|"
    r"motherboard|casing|psu|cooler|pad|chair|desk|dock|hub|stylus|pen-|flashdisk|ssd-|ram-)",
    flags=re.I,
)


def _find_product_node(nodes: List[dict]) -> Optional[dict]:
    for n in nodes:
        t = n.get("@type")
        types = t if isinstance(t, list) else [t]
        if "Product" in types:
            return n
    return None


def _parse_agres_product(html: str, url: str) -> Optional[Dict]:
    nodes = extract_json_ld_nodes(html)
    breadcrumbs = extract_breadcrumb_names(nodes)
    if breadcrumbs and not any("laptop" in b or "macbook" in b for b in breadcrumbs):
        return None
    prod = _find_product_node(nodes)
    if not prod:
        return None
    price_idr = extract_product_price_idr(prod)
    if not price_idr:
        return None

    brand_obj = prod.get("brand")
    brand_hint = brand_obj.get("name", "") if isinstance(brand_obj, dict) else str(brand_obj or "")
    return {
        "source": "agres.id",
        "price_source": "toko_indonesia",
        "url": str(prod.get("url") or url),
        "raw_name": str(prod.get("name") or ""),
        "raw_description": str(prod.get("description") or ""),
        "price_idr": price_idr,
        "brand_hint": brand_hint,
        "category_hint": " ".join(breadcrumbs),
        "sku": str(prod.get("sku") or ""),
    }


def fetch_agres(
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refresh: bool = False,
    max_uncached_requests: Optional[int] = 50,
) -> List[Dict]:
    """Ambil katalog laptop agres.id dari sitemap dengan batas request baru & circuit breaker."""
    xml = fetcher.get(SITEMAP_URL, refresh=refresh)
    if not xml:
        return []

    domain = urlparse(SITEMAP_URL).netloc.lower()
    locs = re.findall(r"<loc>(.*?)</loc>", xml)
    candidate_urls = [
        u.strip()
        for u in locs
        if _LAPTOP_URL_HINTS.search(u) and not _EXCLUDE_URL_HINTS.search(u)
    ]

    items: List[Dict] = []
    has_cache_fn = getattr(fetcher, "has_cache", None)
    checked = 0
    uncached_used = 0

    for url in candidate_urls:
        if limit is not None and len(items) >= limit:
            break

        is_cached = callable(has_cache_fn) and not refresh and has_cache_fn(url)
        if not is_cached:
            if (
                getattr(fetcher, "cache_only", False)
                or fetcher.is_domain_blocked(domain)
                or (max_uncached_requests is not None and uncached_used >= max_uncached_requests)
            ):
                if not callable(has_cache_fn) or refresh:
                    break
                continue
            uncached_used += 1

        checked += 1
        html = fetcher.get(url, refresh=refresh)
        if html:
            parsed = _parse_agres_product(html, url)
            if parsed:
                items.append(parsed)

        if checked % 20 == 0:
            print(f"[agres] {checked}/{len(candidate_urls)} | terkumpul={len(items)}", flush=True)

    print(f"[agres] selesai | terkumpul={len(items)}", flush=True)
    return items
