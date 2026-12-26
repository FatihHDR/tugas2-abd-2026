"""Test helper murni scripts/unduh_data.py (tanpa akses jaringan)."""

from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest

from scripts import unduh_data as u


def test_buat_url_partisi_menyusun_parameter_soda():
    where = "date>='2024-01-01T00:00:00' AND date<'2024-02-01T00:00:00'"
    url = u.buat_url_partisi(where, limit=50000, offset=1000)
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert url.startswith(u.SODA_ENDPOINT + "?")
    assert query["$order"] == ["id"]
    assert query["$limit"] == ["50000"]
    assert query["$offset"] == ["1000"]
    assert query["$where"] == [where]
    assert "id" in query["$select"][0].split(", ")


def test_daftar_partisi_bulan_half_open():
    partisi = u.daftar_partisi_bulan(date(2024, 1, 1), date(2024, 3, 1))
    assert partisi == [
        (date(2024, 1, 1), date(2024, 2, 1)),
        (date(2024, 2, 1), date(2024, 3, 1)),
    ]


def test_daftar_partisi_bulan_mendukung_tanggal_parsial():
    partisi = u.daftar_partisi_bulan(date(2024, 1, 15), date(2024, 3, 10))
    assert partisi == [
        (date(2024, 1, 15), date(2024, 2, 1)),
        (date(2024, 2, 1), date(2024, 3, 1)),
        (date(2024, 3, 1), date(2024, 3, 10)),
    ]


def test_daftar_partisi_bulan_validasi_rentang():
    with pytest.raises(ValueError):
        u.daftar_partisi_bulan(date(2024, 2, 1), date(2024, 1, 1))
