import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as flask_app
from src.engine import parse_storage_specs, parse_weight_kg


client = flask_app.app.test_client()


def _extract_ram_gb(ram_str: str) -> int:
    m = re.search(r"(\d+)", str(ram_str or ""))
    return int(m.group(1)) if m else 0


def _extract_inches(display_str: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", str(display_str or ""))
    return float(m.group(1)) if m else float("nan")


def _all_items_with_variants(row):
    return [row] + list(row.get("variants") or [])


def _expected_model_count(mask: np.ndarray) -> int:
    df = flask_app.engine.repo.df
    sub = df.loc[mask]
    return len(set(zip(
        sub["brand"].astype(str).str.strip().str.lower(),
        sub["name"].astype(str).str.strip().str.lower(),
    )))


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
    for q in ["gaming maksimal 1 juta", "Lenovo minimal 15 juta dan maksimal 8 juta"]:
        resp = client.get("/api/search", query_string={"q": q, "top": 10})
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

    d_apple = client.get("/api/search", query_string={"q": "laptop apple", "top": 10}).get_json()
    assert d_apple["count"] > 0
    assert "apple" in d_apple["matched_phrases"]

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
    assert stats["total_documents"] > 0
    assert stats["price_note"]

    search_resp = client.get("/api/search", query_string={"q": "thinkpad", "top": 5})
    assert search_resp.status_code == 200
    search_data = search_resp.get_json()
    assert search_data["catalog_size"] == stats["total_documents"]


def test_paket1_audit_price_component_and_conversational_queries():
    df = flask_app.engine.repo.df
    price = df["price_idr"].astype(int).to_numpy()
    brand = df["brand"].astype(str).str.strip().str.lower()
    ram = pd.to_numeric(df["ram"].astype(str).str.extract(r"(\d+)")[0], errors="coerce").fillna(0).to_numpy()
    weight = df["weight"].apply(parse_weight_kg).to_numpy(dtype=float)
    inches = pd.to_numeric(df["display"].astype(str).str.extract(r"(\d+(?:\.\d+)?)")[0], errors="coerce").to_numpy(dtype=float)
    stor = df["storage"].apply(parse_storage_specs)
    ssd = stor.apply(lambda d: d["ssd_gb"]).to_numpy(dtype=int)
    hdd = stor.apply(lambda d: d["hdd_gb"]).to_numpy(dtype=int)
    lenovo = (brand == "lenovo").to_numpy()

    cases = [
        ("laptop harga maksimal 8 juta", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal 8 juta dong", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal Rp8 juta", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("budget Rp 8 juta", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("budget saya 8 juta", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("maksimal 8.000.000", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("≤ 8 juta", price <= 8_000_000, lambda item: item["price_idr"] <= 8_000_000),
        ("minimal 5 juta dan maksimal 8 juta", (price >= 5_000_000) & (price <= 8_000_000), lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("antara 5 dan 8 juta", (price >= 5_000_000) & (price <= 8_000_000), lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo minimal 5 juta dan maksimal 8 juta", lenovo & (price >= 5_000_000) & (price <= 8_000_000), lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo maksimal 8 juta dan minimal 5 juta", lenovo & (price >= 5_000_000) & (price <= 8_000_000), lambda item: 5_000_000 <= item["price_idr"] <= 8_000_000),
        ("Lenovo maksimal Rp8 juta", lenovo & (price <= 8_000_000), lambda item: item["price_idr"] <= 8_000_000),
        ("Lenovo minimal 15 juta dan maksimal 8 juta", price < 0, lambda item: False),
        ("8,5 juta ke bawah", price <= 8_500_000, lambda item: item["price_idr"] <= 8_500_000),
        ("minimal RAM 16 GB", ram >= 16, lambda item: _extract_ram_gb(item["ram"]) >= 16),
        ("RAM maksimal 8 GB", (ram > 0) & (ram <= 8), lambda item: 0 < _extract_ram_gb(item["ram"]) <= 8),
        ("Lenovo RAM maksimal 8 GB", lenovo & (ram > 0) & (ram <= 8), lambda item: 0 < _extract_ram_gb(item["ram"]) <= 8),
        ("SSD 0,5 TB", ssd >= 500, lambda item: parse_storage_specs(item["storage"])["ssd_gb"] >= 500),
        ("SSD maksimal 256 GB", (ssd > 0) & (ssd <= 256), lambda item: 0 < parse_storage_specs(item["storage"])["ssd_gb"] <= 256),
        ("HDD 1TB", hdd >= 1000, lambda item: parse_storage_specs(item["storage"])["hdd_gb"] >= 1000),
        ("Lenovo berat minimal 2 kg", lenovo & np.isfinite(weight) & (weight >= 2.0), lambda item: parse_weight_kg(item["weight"]) >= 2.0),
        ("layar minimal 15 inci", np.isfinite(inches) & (inches >= 15.0), lambda item: _extract_inches(item["display"]) >= 15.0),
    ]

    for query, mask, item_pred in cases:
        resp = client.get("/api/search", query_string={"q": query, "top": 100})
        assert resp.status_code == 200
        data = resp.get_json()
        expected_cands = _expected_model_count(mask)
        assert data["total_candidates"] == expected_cands, f"Mismatch kandidat pada {query}: dapat {data['total_candidates']}, seharusnya {expected_cands}"
        for r in data["results"]:
            for cfg in _all_items_with_variants(r):
                assert item_pred(cfg), f"Pelanggaran constraint pada {query}: {cfg}"


def test_paket2_audit_brand_submodel_and_explicit_spec_queries():
    df = flask_app.engine.repo.df
    brand = df["brand"].astype(str).str.strip().str.lower()
    name = df["name"].astype(str).str.strip().str.lower()
    cpu = df["cpu"].astype(str).str.strip().str.lower()
    gpu = df["gpu"].astype(str).str.strip().str.lower()
    os_col = df["os"].astype(str).str.strip().str.lower()
    disp = df["display"].astype(str).str.strip().str.lower()
    cat = df["category"].astype(str).str.strip().str.lower()
    has_touch = disp.str.contains("touchscreen", regex=False).to_numpy()
    is_conv = cat.str.contains(r"2 in 1|convertible", regex=True).to_numpy()

    cases = [
        ("bukan Asus", (brand != "asus").to_numpy(), lambda r: r["brand"].lower() != "asus"),
        ("selain Asus", (brand != "asus").to_numpy(), lambda r: r["brand"].lower() != "asus"),
        ("jangan Asus", (brand != "asus").to_numpy(), lambda r: r["brand"].lower() != "asus"),
        ("Asus atau Lenovo", brand.isin(["asus", "lenovo"]).to_numpy(), lambda r: r["brand"].lower() in {"asus", "lenovo"}),
        ("Lenovo atau Asus", brand.isin(["asus", "lenovo"]).to_numpy(), lambda r: r["brand"].lower() in {"asus", "lenovo"}),
        ("MacBook Air", (name.str.contains(r"\bmacbook\b", regex=True) & name.str.contains(r"\bair\b", regex=True)).to_numpy(), lambda r: "macbook" in r["name"].lower() and "air" in r["name"].lower()),
        ("MacBook M3", (name.str.contains(r"\bmacbook\b", regex=True) & cpu.str.contains(r"\bapple\s+m3\b", regex=True)).to_numpy(), lambda r: "macbook" in r["name"].lower() and "m3" in r["cpu"].lower()),
        ("wajib touchscreen", has_touch, lambda r: "touchscreen" in r["display"].lower()),
        ("tanpa touchscreen", ~has_touch, lambda r: "touchscreen" not in r["display"].lower()),
        ("laptop 2 in 1 touch screen", is_conv & has_touch, lambda r: ("2 in 1" in r["category"].lower() or "convertible" in r["category"].lower()) and "touchscreen" in r["display"].lower()),
        ("RTX 4060", gpu.str.contains(r"\brtx\s*4060\b", regex=True).to_numpy(), lambda r: "4060" in r["gpu"].lower()),
        ("Windows 11", (os_col == "windows 11").to_numpy(), lambda r: r["os"].lower() == "windows 11"),
        ("Intel Core i5", cpu.str.contains(r"\bintel\s+core\s+i5\b", regex=True).to_numpy(), lambda r: "intel core i5" in r["cpu"].lower()),
        ("Linux", (os_col == "linux").to_numpy(), lambda r: r["os"].lower() == "linux"),
    ]

    for query, mask, row_pred in cases:
        resp = client.get("/api/search", query_string={"q": query, "top": 100})
        assert resp.status_code == 200
        data = resp.get_json()
        expected_cands = _expected_model_count(mask)
        assert data["total_candidates"] == expected_cands, f"Mismatch kandidat pada {query}: dapat {data['total_candidates']}, seharusnya {expected_cands}"
        for r in data["results"]:
            assert row_pred(r), f"Pelanggaran kartu utama pada {query}: {r}"

    d_al = client.get("/api/search", query_string={"q": "Asus atau Lenovo", "top": 100}).get_json()
    d_la = client.get("/api/search", query_string={"q": "Lenovo atau Asus", "top": 100}).get_json()
    assert [r["id"] for r in d_al["results"]] == [r["id"] for r in d_la["results"]]