"""Import an Open Food Facts CSV export as shared, provenance-aware catalogue products."""

import argparse
import csv
import gzip
import io
import re
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.db import catalogue
from app.db.tables import active_release, portion, product, product_state, profile_revision
from app.domain.food_groups import FoodGroup, classify_packaged
from app.domain.identity import ProductState, Status
from app.domain.quantity import Unit
from app.domain.revisions import nutrition_hash
from app.domain.shops import shops_of
from app.domain.values import Source
from app.importers.off import OFF_FIELDS, _off_value, detect_basis, off_values
from app.services import food_info
from app.services.food_info import product_info
from app.services.search import normalize, refresh_search_text, search_text_for

BRANDS = (
    "Monster", "Monster Energy", "Red Bull", "Joker", "Tropicana", "Innocent", "innocent",
    "Granini", "Oasis", "McCain", "Mc Cain", "Findus", "Marque Repère", "Marque Repere",
    "Eco+", "Eco +", "E.Leclerc", "E. Leclerc", "Leclerc", "Bonduelle", "Fleury Michon",
    "Panzani", "Barilla", "Lustucru", "Danone", "Lactel", "Président", "Herta", "LU",
    "Bonne Maman", "Andros", "Bénénuts", "Lay's", "Lays", "Pringles", "Coca-Cola", "Pepsi",
    "Orangina", "Lipton", "Fanta", "Schweppes", "Cristaline", "Evian", "Volvic", "Perrier",
)


EXPORT = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
_COLUMNS = [
    "code", "last_modified_datetime", "product_name", "brands", "quantity", "product_quantity",
    "countries_tags", "stores", "main_category_en", "data_quality_errors_tags", *OFF_FIELDS.values(),
]


def _export_rows(chunks: Iterable[bytes]) -> Iterator[dict[str, str]]:
    """The French rows of the official export (tab-separated, no quoting), read as it arrives."""
    unzip = zlib.decompressobj(wbits=31)
    names: list[str] = []
    rest = b""
    for chunk in chunks:
        try:
            *lines, rest = (rest + unzip.decompress(chunk)).split(b"\n")
        except zlib.error as exc:
            raise ValueError("Not the Open Food Facts export") from exc
        for line in lines:
            if names and b"en:france" not in line:
                continue
            cells = line.decode("utf-8-sig").rstrip("\r").split("\t")
            if not names:
                names = cells
            elif len(cells) != len(names):
                raise ValueError("Malformed Open Food Facts export row")
            else:
                yield dict(zip(names, cells, strict=True))
    if not unzip.eof:
        raise ValueError("The Open Food Facts export ended too early")


# People who scanned a product in the last year. One alone is often a leftover or a mistake, and
# leaving those out keeps the database well inside a free plan (0.5 GB).
_LEAST_SCANS = 2


def _wanted(row: dict[str, str]) -> bool:
    """Sold by a big French shop or one of ``BRANDS``, usable, and scanned by several people."""
    return bool(
        (row["brands"] in BRANDS or shops_of(normalize(row["brands"]), normalize(row["stores"])))
        and row["energy-kcal_100g"] and float(row["unique_scans_n"] or 0) >= _LEAST_SCANS
        and _checked(row)[0] is None
    )


def download_snapshot(client: httpx.Client, path: Path) -> int:
    """Keep what French shops sell from the official export (1.6 GB, about 3 minutes; only the
    rows kept are stored). The most scanned come first, which also ranks equal search results."""
    headers = {"User-Agent": "FoodCoach/0.1 (personal nutrition catalogue)"}
    with client.stream("GET", EXPORT, headers=headers) as response:
        response.raise_for_status()
        rows = [row for row in _export_rows(response.iter_raw()) if _wanted(row)]
    if not rows:
        raise ValueError("Open Food Facts export contains no products")
    rows.sort(key=lambda row: -float(row["unique_scans_n"]))
    write_snapshot(path, rows)
    return len(rows)


def write_snapshot(path: Path, rows: Iterable[dict[str, str]]) -> None:
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, _COLUMNS, restval="", extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = text.getvalue().encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.stem}.tmp{path.suffix}")
    try:
        temporary.write_bytes(gzip.compress(data, mtime=0) if path.suffix == ".gz" else data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass
class ImportReport:
    imported: int
    skipped: list[str]


def read_snapshot(path: Path) -> Iterator[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if not {"code", "product_name", "quantity", "countries_tags"} <= set(reader.fieldnames or []):
            raise ValueError("Missing required Open Food Facts CSV columns")
        for line, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed Open Food Facts CSV row {line}")
            yield row


# Without a declared quantity, a product of these groups is weighed in grams...
_WEIGHED = frozenset(FoodGroup) - {
    FoodGroup.OTHER, FoodGroup.DRINK, FoodGroup.SUGARY_DRINK, FoodGroup.JUICE, FoodGroup.ALCOHOL,
}
# ... unless it is of a kind that is also sold by volume and says it may be.
_MIXED = frozenset((FoodGroup.DAIRY, FoodGroup.DISH, FoodGroup.FAT, FoodGroup.SWEET))
_BY_VOLUME = re.compile(
    r"\b(?:drinks?|beverages?|boissons?|a boire|smoothies?|milkshakes?|juices?|jus|nectars?|syrups?"
    r"|sirops?|soups?|soupes?|veloutes?|gazpachos?|bouillons?|broths?|oils?|huiles?|vinegars?"
    r"|vinaigres?|vinaigrettes?|sauces?|ice creams?|glaces?|sorbets?"
    r"|milks?(?! (?:breads?|chocolates?|rolls?))|(?<!au )laits?|creams?|cremes?)\b"
)


def _basis(row: dict[str, str], group: FoodGroup | None) -> Unit | None:
    """Grams or millilitres: as declared, else grams for what is clearly solid food. Checked on
    70,000 products that do declare it, the second rule was right for 99.5%."""
    declared = detect_basis(row.get("quantity"))
    if declared is not None or group not in _WEIGHED:
        return declared
    if group is FoodGroup.FRUIT_VEG and not row.get("main_category_en"):
        return None  # a fruit in the name alone is as often a drink's flavour
    text = normalize(f"{row.get('main_category_en') or ''} {row.get('product_name') or ''}")
    if group in _MIXED and _BY_VOLUME.search(text.replace("-", " ")):
        return None
    return Unit.G


def _group(row: dict[str, str]) -> FoodGroup | None:
    sugars = _off_value(row.get("sugars_100g"))
    return classify_packaged(
        row.get("main_category_en"), row.get("product_name") or "",
        sugars.range.lower if sugars.known else None,
    )


def _checked(row: dict[str, str]) -> tuple[str | None, Unit | None, FoodGroup | None]:
    """Why the row cannot be used (or ``None``), its basis and its food group."""
    code = (row.get("code") or "").strip()
    category = (row.get("main_category_en") or "").lower().replace("-", " ")
    package = _off_value(row.get("product_quantity"))
    group = _group(row)
    basis = _basis(row, group)
    reason = None
    if not code.isascii() or not code.isdecimal() or not 8 <= len(code) <= 14:
        reason = "missing or invalid barcode"
    elif not (row.get("product_name") or "").strip():
        reason = "missing name"
    elif "en:france" not in (row.get("countries_tags") or "").split(","):
        reason = "not marked for the French market"
    elif category in {"soap", "soaps"} or any(term in category for term in (
        "detergent", "pet food", "dog food", "cat food", "shampoo", "toothpaste", "cosmetic",
    )):
        reason = "non-food category"
    elif basis is None:
        reason = "basis not declared in quantity"
    elif row.get("data_quality_errors_tags"):
        reason = "source quality error"
    elif row.get("product_quantity") and (not package.known or package.range.lower <= 0):
        reason = "invalid package quantity"
    return reason, basis, group


_TOGETHER = 1000  # new products written in one go


def import_supermarket(conn: Connection, rows: Iterable[dict[str, str]]) -> ImportReport:
    release = catalogue.create_release(conn, "Open Food Facts supermarket snapshot")
    existing = {code: (pid, unit) for code, pid, unit in conn.execute(sa.select(
        product.c.barcode, product.c.id, product.c.basis_unit,
    ).where(
        product.c.owner == "catalogue", product.c.barcode.is_not(None),
    ))}
    states = catalogue.load_states(conn)
    live_hashes = dict(conn.execute(sa.select(
        product_state.c.product_id, profile_revision.c.nutrition_hash,
    ).join(profile_revision, profile_revision.c.id == product_state.c.active_revision_id).where(
        product_state.c.release_id == sa.select(active_release.c.release_id).scalar_subquery(),
    )).all())
    packages = dict(conn.execute(sa.select(portion.c.product_id, portion.c.amount).where(
        portion.c.label == "package",
    )).all())
    known_stores = dict(conn.execute(sa.select(product_info.c.product_id, product_info.c.stores).where(
        product_info.c.stores.is_not(None),
    )).all())
    imported = 0
    skipped = []
    info: dict[int, dict[str, object]] = {}
    new: dict[str, tuple[catalogue.NewProduct, dict[str, object]]] = {}

    def add_new() -> None:
        products = [p for p, _ in new.values()]
        ids = catalogue.add_products(conn, release, Source.OFF_CONTRIBUTOR, products)
        for pid, (p, facts) in zip(ids, new.values(), strict=True):
            existing[p.barcode] = (pid, p.basis_unit.value)
            live_hashes[pid] = nutrition_hash(p.values)
            packages[pid] = p.package
            info[pid] = {"product_id": pid, **facts}
        new.clear()

    for row in rows:
        code = (row.get("code") or "").strip()
        reason, basis, group = _checked(row)
        if code in new:
            add_new()  # the same barcode twice: the second updates the first
        if reason is None and code in existing and existing[code][1] != basis.value:
            reason = "existing barcode has a different basis"
        if reason:
            skipped.append(f"{code or '(no barcode)'}: {reason}")
            continue
        imported += 1
        name, category = row["product_name"].strip(), row.get("main_category_en") or None
        stores = row.get("stores") or None
        values = off_values({field: row.get(field) for field in OFF_FIELDS.values()})
        package = _off_value(row.get("product_quantity"))
        amount = package.range.lower if package.known else None
        raw = {field: value for field, value in row.items() if value}
        facts = {"food_group": group.value if group else None, "category": category, "stores": stores}
        if code not in existing:
            text = search_text_for(name, row.get("brands"), [category] if category else [], stores)
            new[code] = (catalogue.NewProduct(
                name=name, brand=row.get("brands"), basis_unit=basis, barcode=code, search_text=text,
                raw=raw, values=values, package=amount,
            ), facts)
            if len(new) == _TOGETHER:
                add_new()
            continue
        pid = existing[code][0]
        # Recent exports leave most stores out: the ones known are kept.
        info[pid] = {"product_id": pid, **facts, "stores": stores or known_stores.get(pid)}
        # The new release already carries unchanged states; avoid per-product reads on refresh.
        if live_hashes.get(pid) == nutrition_hash(values) and (
            amount is None or amount == packages.get(pid)
        ):
            continue
        outcome = catalogue.add_source_revision(
            conn, pid, Source.OFF_CONTRIBUTOR, code, raw, values,
        )
        catalogue.set_product_state(
            conn, release, pid, states.get(pid, ProductState(Status.ACTIVE)),
            outcome.live_revision_id,
        )
        if amount:
            updated = conn.execute(sa.update(portion).where(
                portion.c.product_id == pid, portion.c.label == "package",
            ).values(amount=amount, kind="package")).rowcount
            if not updated:
                conn.execute(sa.insert(portion).values(
                    product_id=pid, label="package", amount=amount, kind="package",
                ))
    add_new()
    food_info.save(conn, list(info.values()))
    refresh_search_text(conn, list(info))
    catalogue.activate_release(conn, release)
    return ImportReport(imported, skipped)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Open Food Facts CSV or CSV.gz snapshot")
    parser.add_argument("--download", action="store_true", help="Download what French shops sell; do not import")
    parser.add_argument("--skipped-report", type=Path, help="Write every skipped barcode and reason")
    args = parser.parse_args()
    if args.download:
        with httpx.Client(timeout=120, follow_redirects=True) as client:
            count = download_snapshot(client, args.snapshot)
        print(f"Downloaded {count} source records to {args.snapshot}")
        return
    from app.config import get_settings
    from app.db.engine import make_engine

    engine = make_engine(get_settings().database_url)
    try:
        with engine.begin() as conn:
            report = import_supermarket(conn, read_snapshot(args.snapshot))
    finally:
        engine.dispose()
    print(f"Imported {report.imported} products; skipped {len(report.skipped)} records.")
    for reason, count in Counter(line.partition(": ")[2] for line in report.skipped).items():
        print(f"  {reason}: {count}")
    if args.skipped_report:
        args.skipped_report.parent.mkdir(parents=True, exist_ok=True)
        args.skipped_report.write_text("\n".join(report.skipped) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
