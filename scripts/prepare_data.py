import argparse
import json
import shutil
import time
from pathlib import Path
from urllib.request import urlopen

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

DATA = Path("data")
SOURCE = "https://d37ci6vzurychx.cloudfront.net/trip-data/"
COLUMNS = [
    "PULocationID", "DOLocationID", "tpep_pickup_datetime", "tpep_dropoff_datetime",
    "VendorID", "passenger_count", "trip_distance", "RatecodeID", "payment_type",
    "fare_amount", "tip_amount", "total_amount",
]


def download(month):
    name = f"yellow_tripdata_{month}.parquet"
    local = DATA / "source" / name
    local.parent.mkdir(exist_ok=True)
    if local.exists() and has_parquet_footer(local):
        return local, SOURCE + name
    temporary = local.with_suffix(".partial")
    # Check the length and footer before publishing a cache entry.
    for attempt in range(3):
        try:
            with urlopen(SOURCE + name, timeout=90) as response, temporary.open("wb") as target:
                size = response.headers.get("Content-Length")
                shutil.copyfileobj(response, target)
            if (size is not None and temporary.stat().st_size != int(size)
                    or not has_parquet_footer(temporary)):
                raise OSError(f"Incomplete Parquet download for {month}")
            temporary.replace(local)
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    return local, SOURCE + name


def has_parquet_footer(path):
    if path.stat().st_size < 8:
        return False
    with path.open("rb") as stream:
        stream.seek(-4, 2)
        return stream.read() == b"PAR1"


def main():
    parser = argparse.ArgumentParser(description="Prepare the NYC TLC Yellow Taxi data for Hadoop.")
    parser.add_argument("--target-gib", type=float, default=5)
    args = parser.parse_args()
    if args.target_gib <= 0:
        parser.error("--target-gib must be positive")
    target_bytes = int(args.target_gib * 1024**3)
    DATA.mkdir(exist_ok=True)
    temp = DATA / "trips.partial"
    final = DATA / "trips.tsv"
    months = (f"{year}-{month:02d}" for year in range(2024, 2026) for month in range(1, 13))
    sources = []
    rows = 0
    options = csv.WriteOptions(include_header=False, delimiter="\t", quoting_style="none")
    with temp.open("wb") as output:
        for month in months:
            local, url = download(month)
            for batch in pq.ParquetFile(local).iter_batches(columns=COLUMNS):
                # Normalize the first field and keep all selected trip fields in the TSV.
                category = pc.fill_null(pc.cast(batch.column(0), pa.string()), "UNKNOWN")
                batch = pa.RecordBatch.from_arrays(
                    [category, *batch.columns[1:]], ["category", *COLUMNS[1:]]
                )
                csv.write_csv(batch, output, write_options=options)
                rows += batch.num_rows
            sources.append({"month": month, "url": url, "parquet_bytes": local.stat().st_size})
            print(f"{month}: {output.tell():,} bytes, {rows:,} rows", flush=True)
            if output.tell() >= target_bytes:
                break
        if output.tell() < target_bytes:
            raise SystemExit("Available source months did not reach the requested size.")
    temp.replace(final)
    manifest = {"dataset_bytes": final.stat().st_size, "rows": rows,
                "columns": ["category", *COLUMNS[1:]], "sources": sources}
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
