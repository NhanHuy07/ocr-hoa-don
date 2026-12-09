import argparse
import csv
import unicodedata
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps

from receipt import fields_with_sources, read_receipt


FIELDS = ("seller", "date", "total_vnd")
METHODS = ("max", "label")


def normalize(key, value):
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if key == "total_vnd":
        return int(text)
    if key == "date":
        return date.fromisoformat(text).isoformat()
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def evaluate(labels, split):
    with labels.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"image", "split", *FIELDS}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"CSV cần có các cột {sorted(required)}")
        rows = list(reader)
    paths = [(labels.parent / row["image"]).resolve() for row in rows]
    if len(paths) != len(set(paths)):
        raise ValueError("Mỗi ảnh chỉ được xuất hiện một lần trong bảng nhãn.")
    selected = [(row, path) for row, path in zip(rows, paths) if row["split"].strip() == split]
    if not selected:
        raise ValueError(f"Không có ảnh nào thuộc tập {split}.")

    totals = dict.fromkeys(FIELDS, 0)
    correct = {method: dict.fromkeys(FIELDS, 0) for method in METHODS}
    details = []
    for row, path in selected:
        gold = {key: normalize(key, row[key]) for key in FIELDS}
        with Image.open(path) as source:
            lines, fields = read_receipt(ImageOps.exif_transpose(source).convert("RGB"))
        predictions = {"label": fields, "max": fields_with_sources(lines, "max")}
        for key in FIELDS:
            totals[key] += gold[key] is not None
        for method in METHODS:
            for key in FIELDS:
                value, line = predictions[method][key]
                scored = gold[key] is not None
                ok = scored and normalize(key, value) == gold[key]
                correct[method][key] += ok
                details.append({
                    "image": row["image"], "method": method, "field": key,
                    "gold": gold[key], "prediction": value,
                    "correct": int(ok) if scored else "",
                    "ocr_line": line.text if line is not None else "",
                })

    outfile = labels.parent / f"results_{split}.csv"
    with outfile.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(details[0]))
        writer.writeheader()
        writer.writerows(details)
    print(f"{split}: {len(selected)} ảnh. Chi tiết: {outfile}")
    for method in METHODS:
        for key in FIELDS:
            count, n = correct[method][key], totals[key]
            score = f"{count}/{n} = {count / n:.1%}" if n else "chưa có nhãn"
            print(f"{method:5} {key:9} {score}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("labels", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()
    evaluate(args.labels, args.split)
