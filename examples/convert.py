"""Convert between CSV and JSON. It needs arguments: start it bare and PyDeck offers a form.

    python convert.py people.csv people.json --to json --pretty
"""
import argparse
import csv
import json
import sys


def main():
    parser = argparse.ArgumentParser(description="Convert a table between CSV and JSON.")
    parser.add_argument("input", help="the file to read")
    parser.add_argument("output", help="the file to write")
    parser.add_argument("--to", choices=["json", "csv"], required=True, help="the format to write")
    parser.add_argument("--pretty", action="store_true", help="indent the JSON output")
    args = parser.parse_args()

    with open(args.input, newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source)) if args.to == "json" else json.load(source)

    with open(args.output, "w", newline="", encoding="utf-8") as target:
        if args.to == "json":
            json.dump(rows, target, indent=2 if args.pretty else None)
        else:
            writer = csv.DictWriter(target, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    print(f"{len(rows)} rows: {args.input} → {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
