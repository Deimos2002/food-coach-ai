# French supermarket catalogue

`supermarket-france.csv.gz` holds **77,301 source records** marked `en:france`, one per
barcode, from two Open Food Facts exports:

- **39,701 of 2026-10-15**, kept as they were: Leclerc-tagged products and popular brands. They
  carry the store tags, which newer exports mostly leave empty.
- **37,600 of 2026-12-30**, for other barcodes: what `--download` keeps from the
  [official export](https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz).
  That is a French-market product, with calories and a usable quantity, from a big shop
  (`app/domain/shops.py`) or a popular brand (`BRANDS`), scanned by at least two people in the
  last year. The most scanned come first, which also orders equal search results.

They give **67,893 usable products**; 9,408 records are skipped, mostly because nothing says
whether they are measured in grams or millilitres. By shop, named on the packet, by its own brand
or in the store tags (a product can count for several):

| Shop | Products | Shop | Products |
|---|---|---|---|
| Leclerc | 19,435 | Casino | 2,654 |
| Carrefour | 11,437 | Monoprix | 2,464 |
| Super U | 8,527 | Aldi | 2,012 |
| Lidl | 6,565 | Picard | 1,950 |
| Auchan | 6,299 | Franprix | 1,329 |
| Intermarché | 4,580 | | |

The gzip snapshot's SHA-256 is
`154c0a70dc7767e13a8eaaa4a61c372d9be5d2f95b4324e33d9ff79ff3289431`.
Each row preserves its source barcode, URL, modification date, declared quantity,
French-market tags, category, source quality errors, and available nutrient fields.
CSV decimal strings are never converted through floating point.

This is **not a shop's complete inventory or a stock/availability feed**. The
selection uses brand names and store tags in Open Food Facts, not the shops' own
lists. Unlisted products, untagged brands outside the selection, and
records without usable quantities can be absent. French-market tags can also include imported package variants:
match the barcode and package size to the item in hand.

## Import and refresh locally

With the backend virtual environment active and `DATABASE_URL` configured for the
local development database, run from `backend/`:

```powershell
python -m app.importers.supermarket catalogue_data/supermarket-france.csv.gz --skipped-report data/supermarket-skipped.txt
```

The importer creates a new shared catalogue release, carries existing products
forward, and deduplicates by catalogue barcode. It never changes user-owned
products. Nutrition changes use the existing revision-review rules; retired or
merged catalogue identities retain their states. Unknown nutrients stay unknown;
reported zero remains known zero. Declared package amounts become package portions.
English category terms are searchable without replacing the source product name.

Records without a name, French-market tag or valid barcode are skipped. So are records
without a gram/ml basis: the declared quantity gives it, and without one, clearly solid food
(croissants, ham, pasta) is measured in grams. On 70,000 records that do declare a unit, that
rule agreed with the label for 99.5%. Drinks, milks, oils, soups and sauces are never guessed. Records flagged with source quality errors or invalid package
amounts are also skipped, as are recognized non-food and pet-food categories.
A barcode's existing basis cannot change on refresh.
The command prints counts and can write the complete skip report to the ignored
`data/` directory. Products whose nutrition is entirely absent may still be
imported, with every nutrient unknown.

To download a fresh snapshot without modifying the database:

```powershell
python -m app.importers.supermarket --download data/supermarket-refresh.csv.gz
python -m app.importers.supermarket data/supermarket-refresh.csv.gz --skipped-report data/supermarket-refresh-skipped.txt
```

The downloader reads the official export once (1.6 GB, about 3 minutes) and stores only the
rows it keeps. Failed responses and malformed exports do not replace an existing snapshot.
Importing a refresh adds to the catalogue: products it does not list, and known store tags,
stay. The importer also accepts other Open Food Facts CSV
exports with the required columns; this permits broader future selections without
changing the database schema.

## Source and attribution

Data: **Open Food Facts**, under the
[Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).
Individual database contents are covered by the
[Database Contents License](https://opendatacommons.org/licenses/dbcl/).
Keep this attribution and applicable database-license obligations when sharing
the dataset. No product images are included.

Official references:

- [Downloading a country or brand export](https://support.openfoodfacts.org/help/fr-fr/12-donnees-api/89-je-souhaite-un-export-csv-pour-un-pays-une-marque-en-particulier)
- [API usage and bulk-export guidance](https://openfoodfacts.github.io/openfoodfacts-server/api/)

Open Food Facts is contributor data, not independently verified label data. Values
are stored as `off_contributor`, never promoted to verified label values. Source
formulations can be older than today's package; `last_modified_datetime` is retained
in the raw source record. Estimated nutrient fields are not imported or used to
fill missing published fields.

The shared OFF decoder converts `caffeine_100g` from grams to the app's milligrams
using `Decimal(1000)` and records a converted derivation. OFF's `alcohol_100g` is
alcohol by volume, not grams: positive values remain unknown in the app; an explicit
zero remains known zero. See the [official CSV field definitions](https://github.com/openfoodfacts/openfoodfacts-server/blob/main/html/data-fields.txt).
