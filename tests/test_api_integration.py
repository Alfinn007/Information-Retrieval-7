import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as flask_app
from src.engine import parse_storage_specs, parse_weight_kg


client = flask_app.app.test_client()


def _extract_inches(display_str: str) -> float:
    m = re.search(r'(\d+(?:\.\d+)?)', str(display_str))
    return float(m.group(1)) if m else float('nan')


def _extract_ram_gb(ram_str: str) -> int:
    m = re.search(r'(\d+)', str(ram_str or ''))
    return int(m.group(1)) if m else 0


def _all_items_with_variants(row):
    return [row] + list(row.get("variants") or [])


def _count_expected_models(df, predicate) -> int:
    models = set()
    for _, row in df.iterrows():
        if predicate(row):
            models.add((str(row["brand"]).strip().lower(), str(row["name"]).strip().lower()))
    return len(models)


def test_homepage_and_validation():
    home = client.get("/")
    assert home.status_code == 200

    assert client.get("/api/search").status_code == 400
    assert client.get("/api/search?q=   ").status_code == 400
    assert client.get("/api/search?q=laptop&top=0").status_code == 400
    assert client.get("/api/search?q=laptop&top=-1").status_code == 400
    assert client.get("/api/search?q=laptop&top=abc").status_code == 400
    assert client.get("/api/search?q=laptop&top=101").status_code == 400


def test_impossible_query_returns_empty_200():
    resp = client.get("/api/search", query_string={"q": "gaming RTX 4060 maksimal 5 juta", "top": 10})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["count"] == 0
    assert data["results"] == []
    assert data["relaxed"] is False


def test_negation_macbook_and_price_equivalence():
    d_no_gaming = client.get("/api/search", query_string={"q": "bukan laptop gaming", "top": 10}).get_json()
    assert d_no_gaming["count"] > 0
    assert all(r["category"].lower() != "gaming" for r in d_no_gaming["results"])

    d_mac = client.get("/api/search", query_string={"q": "laptop macbook", "top": 30}).get_json()
    assert d_mac["count"] > 0
    assert all(r["brand"].lower() == "apple" and "macbook" in r["name"].lower() for r in d_mac["results"])

    d_plain = client.get("/api/search", query_string={"q": "laptop maksimal 8000000", "top": 10}).get_json()
    d_rp = client.get("/api/search", query_string={"q": "laptop maksimal Rp8.000.000", "top": 10}).get_json()
    assert d_plain["constraints"] == d_rp["constraints"]
    assert [r["id"] for r in d_plain["results"]] == [r["id"] for r in d_rp["results"]]


def test_zero_constraint_violations_on_dataset():
    checks = [
        ("coding ssd 512gb", lambda r: parse_storage_specs(r["storage"])["ssd_gb"] >= 512 and _extract_ram_gb(r["ram"]) >= 8),
        ("kuliah ringan di bawah 8 juta", lambda r: r["price_idr"] < 8_000_000),
        ("ThinkPad RAM 16 GB", lambda r: "thinkpad" in r["name"].lower() and _extract_ram_gb(r["ram"]) >= 16),
        ("berat maksimal 1,5 kg", lambda r: parse_weight_kg(r["weight"]) <= 1.5),
        ("laptop tanpa HDD maksimal 10 juta", lambda r: parse_storage_specs(r["storage"])["hdd_gb"] == 0 and r["price_idr"] <= 10_000_000),
        ("laptop untuk perkuliahan dan pemrograman di bawah 10 juta", lambda r: r["price_idr"] < 10_000_000 and _extract_ram_gb(r["ram"]) >= 8),
    ]
    for q, pred in checks:
        data = client.get("/api/search", query_string={"q": q, "top": 30}).get_json()
        assert data["count"] > 0, f"Harusnya ada hasil untuk: {q}"
        for r in data["results"]:
            assert pred(r), f"Pelanggaran constraint pada {q}: {r}"


def test_stats_endpoint_and_catalog_size():
    stats_resp = client.get("/api/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()
    assert stats["total_documents"] == 7373
    assert stats["data_mode"] == "unified"
    assert stats["price_note"]

    search_resp = client.get("/api/search", query_string={"q": "thinkpad", "top": 5})
    assert search_resp.status_code == 200
    search_data = search_resp.get_json()
    assert search_data["catalog_size"] == stats["total_documents"]


def test_paket1_audit_price_component_and_conversational_queries():
    df = flask_app.engine.repo.df
    cases = [
        ("laptop harga maksimal 8 juta", lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal 8 juta dong", lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal Rp8 juta", lambda item: item["price_idr"] <= 8_000_000),
        ("budget Rp 8 juta", lambda item: item["price_idr"] <= 8_000_000),
        ("budget saya 8 juta", lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal 8.000.000", lambda item: item["price_idr"] <= 8_000_000),
        ("≤ 8 juta", lambda item: item["price_idr"] <= 8_000_000),
        ("minimal 5 juta dan maksimal 8 juta", lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("antara 5 dan 8 juta", lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo minimal 5 juta dan maksimal 8 juta", lambda item: str(item["brand"]).lower() == "lenovo" and 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo maksimal 8 juta dan minimal 5 juta", lambda item: str(item["brand"]).lower() == "lenovo" and 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo maksimal Rp8 juta", lambda item: str(item["brand"]).lower() == "lenovo" and item["price_idr"] <= 8_000_000),
        ("Lenovo minimal 15 juta dan maksimal 8 juta", lambda item: False),
        ("8,5 juta ke bawah", lambda item: item["price_idr"] <= 8_500_000),
        ("minimal RAM 16 GB", lambda item: _extract_ram_gb(item["ram"]) >= 16),
        ("RAM maksimal 8 GB", lambda item: _extract_ram_gb(item["ram"]) <= 8),
        ("Lenovo RAM maksimal 8 GB", lambda item: str(item["brand"]).lower() == "lenovo" and _extract_ram_gb(item["ram"]) <= 8),
        ("RAM 128GB", lambda item: _extract_ram_gb(item["ram"]) >= 128),
        ("SSD 0,5 TB", lambda item: parse_storage_specs(item["storage"])["ssd_gb"] >= 500),
        ("SSD maksimal 256 GB", lambda item: 0 < parse_storage_specs(item["storage"])["ssd_gb"] <= 256),
        ("HDD 1TB", lambda item: parse_storage_specs(item["storage"])["hdd_gb"] >= 1000),
        ("Lenovo berat minimal 2 kg", lambda item: str(item["brand"]).lower() == "lenovo" and parse_weight_kg(item["weight"]) >= 2.0),
        ("layar minimal 15 inci", lambda item: _extract_inches(item["display"]) >= 15.0),
    ]

    for query, item_pred in cases:
        expected_cands = _count_expected_models(df, item_pred)
        resp = client.get("/api/search", query_string={"q": query, "top": 100})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["total_candidates"] == expected_cands, f"Mismatch kandidat pada {query}: dapat {data['total_candidates']}, ekspektasi {expected_cands}"
        for r in data["results"]:
            for cfg in _all_items_with_variants(r):
                cfg_with_brand = {**cfg, "brand": r["brand"]}
                assert item_pred(cfg_with_brand), f"Pelanggaran constraint pada {query}: {cfg}"


def test_paket2_audit_brand_submodel_and_explicit_spec_queries():
    df = flask_app.engine.repo.df
    cases = [
        ("bukan Asus", lambda r: str(r["brand"]).lower() != "asus"),
        ("selain Asus", lambda r: str(r["brand"]).lower() != "asus"),
        ("jangan Asus", lambda r: str(r["brand"]).lower() != "asus"),
        ("Asus atau Lenovo", lambda r: str(r["brand"]).lower() in {"asus", "lenovo"}),
        ("Lenovo atau Asus", lambda r: str(r["brand"]).lower() in {"asus", "lenovo"}),
        ("MacBook Air", lambda r: bool(re.search(r"\bmacbook\b", str(r["name"]).lower()) and re.search(r"\bair\b", str(r["name"]).lower()))),
        ("Lenovo ThinkPad T480", lambda r: str(r["brand"]).lower() == "lenovo" and bool(re.search(r"\bthinkpad\b", str(r["name"]).lower())) and bool(re.search(r"\bt480\b", str(r["name"]).lower()))),
        ("MacBook M3", lambda r: "macbook" in str(r["name"]).lower() and bool(re.search(r"\bapple\s+m3\b", str(r["cpu"]).lower()))),
        ("wajib touchscreen", lambda r: "touchscreen" in str(r["display"]).lower()),
        ("tanpa touchscreen", lambda r: "touchscreen" not in str(r["display"]).lower()),
        (
            "laptop 2 in 1 touch screen",
            lambda r: bool(re.search(r"2 in 1|convertible", str(r["category"]).lower())) and "touchscreen" in str(r["display"]).lower(),
        ),
        ("RTX 4060", lambda r: bool(re.search(r"(?<![a-z0-9])rtx\s*4060(?![a-z0-9])", str(r["gpu"]).lower()))),
        ("NVIDIA RTX 4060", lambda r: bool(re.search(r"(?<![a-z0-9])rtx\s*4060(?![a-z0-9])", str(r["gpu"]).lower()))),
        ("Windows 11", lambda r: str(r["os"]).strip().lower() == "windows 11"),
        ("laptop dengan Windows 11", lambda r: str(r["os"]).strip().lower() == "windows 11"),
        ("Intel Core i5", lambda r: bool(re.search(r"\bintel\s+core\s+i5\b", str(r["cpu"]).lower()))),
        ("Linux", lambda r: str(r["os"]).strip().lower() == "linux"),
    ]

    for query, row_pred in cases:
        expected_cands = _count_expected_models(df, row_pred)
        resp = client.get("/api/search", query_string={"q": query, "top": 100})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["total_candidates"] == expected_cands, f"Mismatch kandidat pada {query}: dapat {data['total_candidates']}, ekspektasi {expected_cands}"
        for r in data["results"]:
            assert row_pred(r), f"Pelanggaran kartu utama pada {query}: {r}"

    d_al = client.get("/api/search", query_string={"q": "Asus atau Lenovo", "top": 100}).get_json()
    d_la = client.get("/api/search", query_string={"q": "Lenovo atau Asus", "top": 100}).get_json()
    assert [r["id"] for r in d_al["results"]] == [r["id"] for r in d_la["results"]]
