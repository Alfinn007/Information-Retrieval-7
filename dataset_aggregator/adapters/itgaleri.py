"""Adapter katalog publik itgaleri.com (listing kategori laptop + JSON-LD Product)."""
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from dataset_aggregator.fetcher import (
    PoliteFetcher,
    extract_json_ld_nodes,
    extract_product_price_idr,
    parse_idr_amount,
)

BASE_URL = "https://itgaleri.com/product-category/laptop/"


def _find_product_node(nodes: List[dict]) -> Optional[dict]:
    for n in nodes:
        t = n.get("@type")
        types = t if isinstance(t, list) else [t]
        if "Product" in types:
            return n
    return None


def _extract_card_url_and_title(card, page_url: str) -> Tuple[str, str]:
    title_link = card.select_one(
        ".wd-entities-title a, .woocommerce-loop-product__title a, h2 a, h3 a"
    )
    if title_link and title_link.get("href"):
        url = urljoin(page_url, title_link["href"].strip())
        title = " ".join(title_link.get_text(" ", strip=True).split())
        return url, title

    for a in card.select("a[href]"):
        href = (a.get("href") or "").strip()
        if "/product/" in href and "add-to-cart=" not in href:
            title_el = card.select_one(".wd-entities-title, .woocommerce-loop-product__title, h2, h3")
            title = " ".join((title_el or a).get_text(" ", strip=True).split())
            return urljoin(page_url, href), title

    return "", ""


def fetch_itgaleri(
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refresh: bool = False,
    max_pages: int = 20,
) -> List[Dict]:
    """Ambil katalog laptop dari itgaleri.com lewat kategori laptop & JSON-LD produk."""
    entries: List[Tuple[str, str, Optional[int]]] = []
    seen_urls = set()
    visited_pages = set()
    current_url: Optional[str] = BASE_URL
    domain = urlparse(BASE_URL).netloc.lower()

    for page in range(1, max_pages + 1):
        if not current_url or current_url in visited_pages:
            break
        if fetcher.is_domain_blocked(domain):
            break
        if limit is not None and len(entries) >= limit:
            break

        visited_pages.add(current_url)
        html = fetcher.get(current_url, refresh=refresh)
        if not html:
            break

        soup = BeautifulSoup(html, "lxml")
        cards = soup.select("li.product")
        if not cards:
            break

        for card in cards:
            prod_url, card_title = _extract_card_url_and_title(card, current_url)
            if not prod_url or "/product/" not in prod_url or prod_url in seen_urls:
                continue
            seen_urls.add(prod_url)

            price_el = (
                card.select_one(".price ins .amount")
                or card.select_one(".price .amount")
                or card.select_one(".price")
            )
            card_price_idr = parse_idr_amount(price_el.get_text(" ", strip=True)) if price_el else None
            entries.append((prod_url, card_title, card_price_idr))

        next_el = soup.select_one("a.next.page-numbers")
        next_href = (next_el.get("href") or "").strip() if next_el else ""
        current_url = urljoin(current_url, next_href) if next_href else None

    print(f"[itgaleri] ditemukan {len(entries)} kandidat URL; mengambil detail spek...", flush=True)

    items: List[Dict] = []
    target_total = len(entries) if limit is None else min(len(entries), limit)
    for idx, (prod_url, card_title, card_price_idr) in enumerate(entries, start=1):
        if fetcher.is_domain_blocked(domain):
            break
        if limit is not None and len(items) >= limit:
            break

        html = fetcher.get(prod_url, refresh=refresh)
        if not html:
            continue

        nodes = extract_json_ld_nodes(html)
        prod = _find_product_node(nodes)
        if not prod:
            continue

        price_idr = extract_product_price_idr(prod) or card_price_idr
        if not price_idr:
            continue

        raw_name = str(prod.get("name") or card_title or "").strip()
        if not raw_name:
            continue

        items.append({
            "source": "itgaleri.com",
            "price_source": "toko_indonesia",
            "url": str(prod.get("url") or prod_url),
            "raw_name": raw_name,
            "raw_description": str(prod.get("description") or ""),
            "price_idr": price_idr,
            "brand_hint": "",
            "category_hint": "",
            "sku": str(prod.get("sku") or ""),
        })

        if idx % 10 == 0:
            print(f"[itgaleri] {idx}/{target_total} | terkumpul={len(items)}", flush=True)

    print(f"[itgaleri] selesai | terkumpul={len(items)}", flush=True)
    return items
