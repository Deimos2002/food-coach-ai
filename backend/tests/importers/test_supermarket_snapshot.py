import gzip

import httpx
import pytest
import respx

from app.importers.supermarket import download_snapshot, read_snapshot


def test_read_gzip_csv_preserves_barcode_and_decimal_strings(tmp_path):
    path = tmp_path / "foods.csv.gz"
    path.write_bytes(gzip.compress(
        b"code,product_name,quantity,countries_tags,sugars_100g\n"
        b"0001234567890,Juice,1 l,en:france,11.123456789012345678\n"
    ))
    row, = read_snapshot(path)
    assert row["code"] == "0001234567890"
    assert row["sugars_100g"] == "11.123456789012345678"


def test_read_rejects_an_error_page_instead_of_treating_it_as_empty_data(tmp_path):
    path = tmp_path / "foods.csv"
    path.write_text("<html>Temporarily unavailable</html>", encoding="utf-8")
    with pytest.raises(ValueError, match="CSV columns"):
        list(read_snapshot(path))


EXPORT = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
HEADER = "code\tproduct_name\tbrands\tquantity\tcountries_tags\tstores\tmain_category_en\tenergy-kcal_100g\tunique_scans_n\tcreator"


def _export(*rows: str) -> bytes:
    return gzip.compress("\n".join([HEADER, *rows]).encode() + b"\n")


@respx.mock
def test_download_keeps_what_french_shops_sell_most_scanned_first(tmp_path):
    respx.get(EXPORT).respond(200, content=_export(
        "0000000000001\tCroissants\tLidl\t\ten:france\t\tButter croissants\t400\t12\tme",
        "0000000000002\tYaourt \"grec\"\tMilbona\t150 g\ten:belgium,en:france\t\tYogurts\t90\t40\tme",
        "0000000000003\tJus\tJoker\t1 l\ten:france\t\t\t45\t3\tme",
        "0000000000004\tYaourt\tLidl\t150 g\ten:spain\t\tYogurts\t90\t9\tme",
        "0000000000005\tYaourt\tUnknown\t150 g\ten:france\t\tYogurts\t90\t9\tme",
        "0000000000006\tYaourt\tLidl\t150 g\ten:france\t\tYogurts\t\t9\tme",
        "0000000000007\tYaourt\tLidl\t150 g\ten:france\t\tYogurts\t90\t\tme",
        "0000000000009\tYaourt\tLidl\t150 g\ten:france\t\tYogurts\t90\t1\tme",
        "0000000000008\tLait\tLidl\t\ten:france\t\tMilks\t46\t9\tme",
    ))
    path = tmp_path / "foods.csv.gz"
    with httpx.Client() as client:
        assert download_snapshot(client, path) == 3
    rows = list(read_snapshot(path))
    assert [r["code"] for r in rows] == ["0000000000002", "0000000000001", "0000000000003"]
    assert rows[0]["product_name"] == 'Yaourt "grec"' and "creator" not in rows[0]


@pytest.mark.parametrize("status,body,error", [
    (503, b"Unavailable", httpx.HTTPStatusError),
    (200, b"<html>Unavailable</html>", ValueError),
    (200, _export("0000000000001\tYaourt\tLidl"), ValueError),
    (200, _export("0000000000001\tYaourt\tLidl\t150 g\ten:france\t\tYogurts\t90\t9\tme")[:-12], ValueError),
])
@respx.mock
def test_failed_download_never_replaces_a_previous_snapshot(tmp_path, status, body, error):
    respx.get(EXPORT).respond(status, content=body)
    path = tmp_path / "foods.csv.gz"
    path.write_bytes(b"previous snapshot")
    with httpx.Client() as client, pytest.raises(error):
        download_snapshot(client, path)
    assert path.read_bytes() == b"previous snapshot"
