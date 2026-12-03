"""Adapter katalog publik kliknklik.com (pagination halaman listing /shop/)."""
import re
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from dataset_aggregator.fetcher import PoliteFetcher, parse_idr_amount

SHOP_URL = "https://www.kliknklik.com/shop/"

_EXCLUDE_HINTS = re.compile(
    r"(?:^|/)(?:mouse|keyboard|headset|earphone|monitor|printer|scanner|router|modem|"
    r"tas|bag|backpack|sleeve|charger|adapter|adaptor|cable|kabel|webcam|speaker|"
    r"cooling-pad|stand-|dock|usb-hub|stylus|flashdisk|antivirus|office-365|ssd-|ram-)"
    r"|\b(?:mouse|keyboard|headset|earphone|earbud|monitor|printer|scanner|router|modem|"
    r"tas\s+laptop|backpack|sleeve|charger|adapter|adaptor|webcam|speaker|cooling\s*pad|"
    r"docking|stylus|flashdisk|antivirus|office\s+365|aio\s*pc|all[\s-]*in[\s-]*one|mini\s*pc|desktop\s*pc)\b",
    flags=re.I,
)


def fetch_kliknklik(
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refresh: bool = False,
    max_pages: int = 25,
) -> List[Dict]:
    """Ambil katalog laptop kliknklik.com langsung dari kartu produk pada halaman listing /shop/."""
    items: List[Dict] = []
    seen_urls = set()
    visited_pages = set()
    current_url: Optional[str] = SHOP_URL
    domain = urlparse(SHOP_URL).netloc.lower()

    for page in range(1, max_pages + 1):
        if not current_url or current_url in visited_pages:
            break
        if fetcher.is_domain_blocked(domain):
            break
        if limit is not None and len(items) >= limit:
            break

        visited_pages.add(current_url)
        html = fetcher.get(current_url, refresh=refresh)
        if not html:
            break

        soup = BeautifulSoup(html, "lxml")
        cards = soup.select(".product")
        if not cards:
            break

        for card in cards:
            if limit is not None and len(items) >= limit:
                break
            link_el = card.select_one("h3.name a, h2 a, a.woocommerce-LoopProduct-link")
            if not link_el:
                continue
            href = (link_el.get("href") or "").strip()
            if not href:
                continue
            prod_url = urljoin(current_url, href)
            if prod_url in seen_urls:
                continue
            seen_urls.add(prod_url)

            title = " ".join(link_el.get_text(" ", strip=True).split())
            if not title:
                continue
            if _EXCLUDE_HINTS.search(prod_url) or _EXCLUDE_HINTS.search(title):
                continue

            price_el = (
                card.select_one(".price ins .amount")
                or card.select_one(".price .amount")
                or card.select_one(".price")
            )
            price_idr = parse_idr_amount(price_el.get_text(" ", strip=True)) if price_el else None
            if not price_idr:
                continue

            full_txt = " ".join(card.get_text(" ", strip=True).split())
            raw_desc = full_txt.split("Quick View", 1)[1].strip() if "Quick View" in full_txt else ""

            items.append({
                "source": "kliknklik.com",
                "price_source": "toko_indonesia",
                "url": prod_url,
                "raw_name": title,
                "raw_description": raw_desc,
                "price_idr": price_idr,
                "brand_hint": "",
                "category_hint": "",
                "sku": "",
            })

        print(f"[kliknklik] hal {page} | terkumpul={len(items)}", flush=True)

        next_el = soup.select_one("a.next.page-numbers")
        next_href = (next_el.get("href") or "").strip() if next_el else ""
        current_url = urljoin(current_url, next_href) if next_href else None

    return items
