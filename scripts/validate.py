import argparse
import csv
from collections import Counter


def count_source(dataset):
    counts = Counter()
    # Stream the dataset without retaining the individual trip records in memory.
    with dataset.open(encoding="utf-8", newline="") as stream:
        for line_num, row in enumerate(csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE), 1):
            if len(row) < 2 or not row[0]:
                raise ValueError(f"Missing category or payload at line {line_num}")
            counts[row[0]] += 1
    return counts


def read_hadoop(path):
    counts = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for category, count in csv.reader(stream, delimiter="\t"):
            if category in counts or int(count) <= 0:
                raise ValueError(f"Invalid or duplicate reducer row for {category!r}")
            counts[category] = int(count)
    return counts


def compare(expected, actual):
    differences = {key: (expected.get(key), actual.get(key))
                   for key in sorted(expected.keys() | actual.keys())
                   if expected.get(key) != actual.get(key)}
    if differences:
        raise ValueError(f"Category differences (Python, Hadoop): {differences}")
    return f"MATCH: {len(expected)} categories, {sum(expected.values()):,} records"


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Compare independent Python and Hadoop counts.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(compare(count_source(args.dataset), read_hadoop(args.output)))


if __name__ == "__main__":
    main()
