"""HTTP fetcher sopan berbasis robots.txt dengan cache lokal & parser JSON-LD."""
import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; LaptopexCatalogAggregator/1.0)"
_MISSING_CODES = {404, 410}
_RATE_OR_BLOCK_CODES = {403, 429, 451}


class PoliteFetcher:
    def __init__(
        self,
        cache_dir: Path,
        delay_sec: float = 1.0,
        timeout: int = 10,
        user_agent: str = DEFAULT_USER_AGENT,
        max_retries: int = 2,
        max_consecutive_errors: int = 4,
        cache_only: bool = False,
    ):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.delay_sec = max(0.0, float(delay_sec))
        self.timeout = int(timeout)
        self.user_agent = user_agent
        self.max_retries = max(1, int(max_retries))
        self.max_consecutive_errors = int(max_consecutive_errors)
        self.cache_only = bool(cache_only)

        self._meta_lock = threading.Lock()
        self._domain_locks: Dict[str, threading.Lock] = {}
        self._local = threading.local()
        self._last_req_ts: Dict[str, float] = {}
        self._consec_errors: Dict[str, int] = {}
        self._blocked_domains: set = set()

    def _get_session(self) -> requests.Session:
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update({"User-Agent": self.user_agent})
            self._local.session = sess
        return sess

    def _get_domain_lock(self, domain: str) -> threading.Lock:
        with self._meta_lock:
            lock = self._domain_locks.get(domain)
            if lock is None:
                lock = threading.Lock()
                self._domain_locks[domain] = lock
            return lock

    def is_domain_blocked(self, domain: str) -> bool:
        with self._meta_lock:
            return domain.lower() in self._blocked_domains

    def get_blocked_domains(self) -> List[str]:
        with self._meta_lock:
            return sorted(self._blocked_domains)

    def _record_success(self, domain: str):
        with self._meta_lock:
            self._consec_errors[domain] = 0

    def _record_error(self, domain: str):
        trip_msg = None
        with self._meta_lock:
            count = self._consec_errors.get(domain, 0) + 1
            self._consec_errors[domain] = count
            if (
                self.max_consecutive_errors > 0
                and count >= self.max_consecutive_errors
                and domain not in self._blocked_domains
            ):
                self._blocked_domains.add(domain)
                trip_msg = (
                    f"[!] Circuit breaker aktif untuk '{domain}' "
                    f"({count} error/timeout beruntun); sisa URL domain ini dilewati."
                )
        if trip_msg:
            print(trip_msg, flush=True)

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        path_l = urlparse(url).path.lower()
        if ".xml" in path_l:
            ext = ".xml"
        elif ".csv" in path_l:
            ext = ".csv"
        else:
            ext = ".html"
        return self.cache_dir / f"{digest}{ext}"

    def has_cache(self, url: str) -> bool:
        """Periksa apakah URL sudah memiliki file cache lokal."""
        return self._cache_path(url).exists()

    def _respect_delay(self, domain: str):
        if self.delay_sec <= 0:
            return
        last = self._last_req_ts.get(domain)
        if last is not None:
            remaining = self.delay_sec - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)

    def get(self, url: str, refresh: bool = False) -> Optional[str]:
        cache_file = self._cache_path(url)
        if cache_file.exists() and not refresh:
            return cache_file.read_text(encoding="utf-8", errors="replace")

        if self.cache_only:
            return None

        domain = urlparse(url).netloc.lower()
        if self.is_domain_blocked(domain):
            return None

        session = self._get_session()
        domain_lock = self._get_domain_lock(domain)

        with domain_lock:
            if self.is_domain_blocked(domain):
                return None

            for attempt in range(self.max_retries):
                self._respect_delay(domain)
                try:
                    resp = session.get(url, timeout=self.timeout)
                    self._last_req_ts[domain] = time.monotonic()
                except requests.RequestException:
                    self._last_req_ts[domain] = time.monotonic()
                    if attempt < self.max_retries - 1:
                        time.sleep(min(2.0, max(0.5, self.delay_sec) * (attempt + 1)))
                        continue
                    self._record_error(domain)
                    return None

                if resp.status_code == 200:
                    resp.encoding = resp.encoding or "utf-8"
                    text = resp.text
                    cache_file.write_text(text, encoding="utf-8")
                    self._record_success(domain)
                    return text

                if resp.status_code in _MISSING_CODES:
                    return None

                if resp.status_code in _RATE_OR_BLOCK_CODES:
                    self._record_error(domain)
                    return None

                if resp.status_code >= 500 and attempt < self.max_retries - 1:
                    time.sleep(min(2.0, max(0.5, self.delay_sec) * (attempt + 1)))
                    continue

                if resp.status_code >= 500:
                    self._record_error(domain)
                return None

        return None


def _flatten_json_ld(obj: Any, out: List[dict]):
    if isinstance(obj, list):
        for item in obj:
            _flatten_json_ld(item, out)
    elif isinstance(obj, dict):
        graph = obj.get("@graph")
        if isinstance(graph, list):
            _flatten_json_ld(graph, out)
        out.append(obj)


def extract_json_ld_nodes(html: str) -> List[dict]:
    """Ekstrak dan ratakan seluruh node JSON-LD (termasuk @graph) dari HTML."""
    blocks = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html or "",
        flags=re.S | re.I,
    )
    nodes: List[dict] = []
    for raw in blocks:
        cleaned = raw.strip()
        if not cleaned:
            continue
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            # Bersihkan control char yang kadang muncul pada deskripsi toko
            sanitized = re.sub(r"[\x00-\x1f]+", " ", cleaned)
            try:
                parsed = json.loads(sanitized)
            except json.JSONDecodeError:
                continue
        _flatten_json_ld(parsed, nodes)
    return nodes


def parse_idr_amount(raw_val: Any) -> Optional[int]:
    """Parse teks atau angka nominal Rupiah menjadi integer IDR positif."""
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, (int, float)):
        val = int(round(float(raw_val)))
        return val if val > 0 else None
    text = str(raw_val).strip()
    if not text:
        return None
    # Hapus simbol mata uang & spasi
    text = re.sub(r"rp\.?", "", text, flags=re.I).strip()
    # Format desimal seperti "27000000.00" atau "27000000,00"
    m_dec = re.match(r"^(\d+)[.,](\d{1,2})$", text)
    if m_dec:
        val = int(round(float(f"{m_dec.group(1)}.{m_dec.group(2)}")))
        return val if val > 0 else None
    # Format ribuan bertitik seperti "33.750.000" atau koma "33,750,000"
    digits = re.sub(r"[^\d]", "", text)
    if not digits:
        return None
    val = int(digits)
    return val if val > 0 else None


_parse_idr_amount = parse_idr_amount


def extract_product_price_idr(product_node: dict) -> Optional[int]:
    """Ambil harga IDR terendah yang valid dari node JSON-LD Product."""
    offers = product_node.get("offers")
    if offers is None:
        return None
    offer_list = offers if isinstance(offers, list) else [offers]

    prices: List[int] = []
    for offer in offer_list:
        if not isinstance(offer, dict):
            continue
        currency = str(offer.get("priceCurrency", "")).strip().upper()
        for key in ("price", "lowPrice"):
            val = parse_idr_amount(offer.get(key))
            if val is not None and (not currency or currency == "IDR"):
                prices.append(val)

        specs = offer.get("priceSpecification")
        if specs is not None:
            spec_list = specs if isinstance(specs, list) else [specs]
            for spec in spec_list:
                if not isinstance(spec, dict):
                    continue
                spec_curr = str(spec.get("priceCurrency", currency)).strip().upper()
                if spec_curr and spec_curr != "IDR":
                    continue
                for key in ("price", "lowPrice"):
                    val = parse_idr_amount(spec.get(key))
                    if val is not None:
                        prices.append(val)

    return min(prices) if prices else None


def extract_breadcrumb_names(nodes: List[dict]) -> List[str]:
    """Ambil daftar nama item breadcrumb dalam huruf kecil."""
    names: List[str] = []
    for node in nodes:
        node_type = node.get("@type")
        types = node_type if isinstance(node_type, list) else [node_type]
        if "BreadcrumbList" not in types:
            continue
        elements = node.get("itemListElement") or []
        if not isinstance(elements, list):
            continue
        for el in elements:
            if not isinstance(el, dict):
                continue
            name = el.get("name")
            if not name and isinstance(el.get("item"), dict):
                name = el["item"].get("name")
            if name:
                names.append(str(name).strip().lower())
    return names
