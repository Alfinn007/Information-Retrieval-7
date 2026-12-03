"""Adapter katalog publik anugrahpratama.com (listing-first kategori notebook & gaming)."""
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from dataset_aggregator.fetcher import (
    PoliteFetcher,
    extract_json_ld_nodes,
    extract_product_price_idr,
    parse_idr_amount,
)

CATEGORY_PAGES = [
    ("https://www.anugrahpratama.com/category/komputer-laptop/laptop-gaming/", "Gaming"),
    ("https://www.anugrahpratama.com/category/komputer-laptop/notebook/", "Notebook"),
]

_NON_LAPTOP_CARD_RX = re.compile(
    r"\b(?:aio(?:\s*pc)?|all[\s-]*in[\s-]*one|mini\s*pc|desktop|ideacentre)\b",
    flags=re.I,
)
_SPEC_IN_TITLE_RX = re.compile(
    r"\b(?:core|i[3579]|ryzen|celeron|pentium|athlon|m[1-5]|\d+\s*gb)\b",
    flags=re.I,
)


def _find_product_node(nodes: List[dict]) -> Optional[dict]:
    for n in nodes:
        t = n.get("@type")
        types = t if isinstance(t, list) else [t]
        if "Product" in types:
            return n
    return None


def fetch_anugrahpratama(
    fetcher: PoliteFetcher,
    limit: Optional[int] = None,
    refresh: bool = False,
    max_pages_per_cat: int = 60,
) -> List[Dict]:
    """Ambil laptop berharga IDR dari listing anugrahpratama.com, fallback JSON-LD hanya bila judul minim spek."""
    items: List[Dict] = []
    fallback_entries: List[Tuple[str, str, int, str]] = []
    seen_urls = set()
    domain = urlparse(CATEGORY_PAGES[0][0]).netloc.lower()

    for base_url, cat_hint in CATEGORY_PAGES:
        if fetcher.is_domain_blocked(domain):
            break
        if limit is not None and len(items) >= limit:
            break

        for page in range(1, max_pages_per_cat + 1):
            if fetcher.is_domain_blocked(domain):
                break
            if limit is not None and len(items) >= limit:
                break

            page_url = base_url if page == 1 else f"{base_url}page/{page}/"
            html = fetcher.get(page_url, refresh=refresh)
            if not html:
                break

            soup = BeautifulSoup(html, "lxml")
            cards = soup.select("li.product")
            if not cards:
                break

            for card in cards:
                if limit is not None and len(items) >= limit:
                    break
                price_el = (
                    card.select_one(".price ins .amount")
                    or card.select_one(".price .amount")
                    or card.select_one(".price")
                )
                price_idr = parse_idr_amount(price_el.get_text(" ", strip=True)) if price_el else None
                if not price_idr:
                    continue

                a = card.select_one("a[href*='/product/']") or card.find("a", href=True)
                if not a:
                    continue
                prod_url = urljoin(page_url, (a.get("href") or "").strip())
                if "/product/" not in prod_url or prod_url in seen_urls:
                    continue
                seen_urls.add(prod_url)

                title_el = card.select_one("h2, h3, .woocommerce-loop-product__title")
                title = " ".join((title_el or a).get_text(" ", strip=True).split())
                if not title or _NON_LAPTOP_CARD_RX.search(title) or _NON_LAPTOP_CARD_RX.search(prod_url):
                    continue

                if _SPEC_IN_TITLE_RX.search(title):
                    items.append({
                        "source": "anugrahpratama.com",
                        "price_source": "toko_indonesia",
                        "url": prod_url,
                        "raw_name": title,
                        "raw_description": "",
                        "price_idr": price_idr,
                        "brand_hint": "",
                        "category_hint": cat_hint,
                        "sku": "",
                    })
                else:
                    fallback_entries.append((prod_url, title, price_idr, cat_hint))

            if page % 5 == 0:
                print(
                    f"[anugrahpratama:{cat_hint}] hal {page} | terkumpul={len(items)}",
                    flush=True,
                )

            if not soup.select_one("a.next.page-numbers"):
                break

        print(
            f"[anugrahpratama:{cat_hint}] selesai kategori | terkumpul={len(items)}",
            flush=True,
        )

    for prod_url, card_title, card_price, cat_hint in fallback_entries:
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
        price_idr = extract_product_price_idr(prod) or card_price
        raw_name = str(prod.get("name") or card_title).strip()
        if _NON_LAPTOP_CARD_RX.search(raw_name):
            continue
        items.append({
            "source": "anugrahpratama.com",
            "price_source": "toko_indonesia",
            "url": str(prod.get("url") or prod_url),
            "raw_name": raw_name,
            "raw_description": str(prod.get("description") or ""),
            "price_idr": price_idr,
            "brand_hint": "",
            "category_hint": cat_hint,
            "sku": str(prod.get("sku") or ""),
        })

    return items
