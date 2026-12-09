import os
import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps


@dataclass
class Line:
    text: str
    box: tuple[int, int, int, int]


def read_lines(image, psm=6):
    """Return lines and their pixel coordinates for an upright PIL image."""
    import pytesseract

    if os.name == "nt" and pytesseract.pytesseract.tesseract_cmd == "tesseract":
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        executable = program_files / "Tesseract-OCR" / "tesseract.exe"
        if not shutil.which("tesseract") and executable.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(executable)

    tessdata = Path(__file__).resolve().parent / "tessdata"
    if all((tessdata / f"{language}.traineddata").is_file() for language in ("vie", "eng")):
        os.environ.setdefault("TESSDATA_PREFIX", str(tessdata))
    data = pytesseract.image_to_data(
        image, lang="vie+eng", config=f"--psm {psm}", output_type=pytesseract.Output.DICT
    )
    groups = {}
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y = data["left"][i], data["top"][i]
        right, bottom = x + data["width"][i], y + data["height"][i]
        groups.setdefault(key, []).append((word, x, y, right, bottom))

    lines = []
    for words in groups.values():
        box = (min(w[1] for w in words), min(w[2] for w in words),
               max(w[3] for w in words), max(w[4] for w in words))
        lines.append(Line(" ".join(w[0] for w in words), box))
    return lines


def fold(text):
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


# Positive integer VND amounts, optionally printed with a zero fractional part.
MONEY_PATTERN = r"(?<![\w.,/+-])(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]00)?\s*(?:vnd|dong|d|₫)?\s*"
MONEY = re.compile(MONEY_PATTERN + r"$")
TOTAL_MONEY = re.compile(MONEY_PATTERN + r"[|}~¡]*\s*$")
NEGATIVE_SUFFIX = re.compile(r"[-−–—~(]\s*$")
DAY = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
TOTAL_LABELS = (
    ("tong tien phai thanh toan", "tong tien phai t toan", "tong tien thanh toan",
     "tong thanh toan", "tong phai tra", "tong tien phai tra", "so tien phai tra",
     "phai thanh toan", "tien can thanh toan", "can thanh toan"),
    ("tong cong", "tong tien hang sau giam", "tong so tien"),
    ("tong tien", "thanh tien"),
)
SKIP_TOTAL = ("tam tinh", "khach dua", "khach tra", "tien thua", "tra lai", "tiet kiem",
              "chiet khau", "da giam", "truoc giam", "giam gia", "tien giam",
              "tong giam", "khuyen mai", "tich luy")


def amount(match):
    return int(re.sub(r"[.,]", "", match[1]))


def positive_total(text):
    match = TOTAL_MONEY.search(text)
    if match and not NEGATIVE_SUFFIX.search(text[:match.start()]):
        return match
    return None


def total_priority(text, allow_variants=False):
    key = " ".join(re.findall(r"[a-z0-9]+", text))
    key = key.replace("phai 1 toan", "phai t toan")
    if any(f" {term} " in f" {key} " for term in SKIP_TOTAL):
        return 0
    subtotal = key == "tong tien hang" or key.startswith("tong tien hang ")
    if subtotal and not key.startswith("tong tien hang sau giam"):
        return 0
    for priority, labels in zip((4, 3, 2), TOTAL_LABELS):
        if any(key == label or key.startswith(label + " ") for label in labels):
            return priority
    if allow_variants:
        words = key.split()
        for label in TOTAL_LABELS[0]:
            prefix = " ".join(words[:len(label.split())])
            if SequenceMatcher(None, label, prefix).ratio() >= 0.84:
                return 1
    return 0


def total_line(lines, allow_variants=False):
    candidates = []
    keys = [fold(line.text) for line in lines]
    for index, key in enumerate(keys):
        priority = total_priority(key, allow_variants)
        if not priority:
            continue
        match = positive_total(key)
        value_at = index
        if match is None and not TOTAL_MONEY.search(key) and index + 1 < len(keys):
            label_box, next_box = lines[index].box, lines[index + 1].box
            height = max(label_box[3] - label_box[1], next_box[3] - next_box[1])
            if abs(center_y(next_box) - center_y(label_box)) <= 2 * height:
                match = MONEY.fullmatch(keys[index + 1])
                value_at = index + 1
        if match:
            candidates.append((priority, value_at, amount(match)))
    if not candidates:
        return None, None
    priority, index, value = max(candidates)
    if any(p == priority and v != value for p, _, v in candidates):
        return None, None
    return value, index


def extract(lines, method="label"):
    """Map each field to a (value, source line index) pair."""
    fields = {key: (None, None) for key in ("seller", "date", "total_vnd")}
    candidates = []
    for i, line in enumerate(lines):
        key = fold(line.text)
        if fields["seller"][0] is None and any(c.isalpha() for c in key):
            fields["seller"] = (lines[i].text, i)
        if fields["date"][0] is None:
            for match in DAY.finditer(key):
                day, month, year = map(int, match.groups())
                try:
                    fields["date"] = (date(year, month, day).isoformat(), i)
                    break
                except ValueError:
                    continue

        if method == "max":
            match = MONEY.search(key)
            if match:
                candidates.append((amount(match), i))

    if method != "max":
        fields["total_vnd"] = total_line(lines)
    elif candidates:
        value, index = max(candidates)
        fields["total_vnd"] = (value, index)
    return fields


def fields_with_sources(lines, method="label"):
    return {
        key: (value, lines[index] if index is not None else None)
        for key, (value, index) in extract(lines, method).items()
    }


def scaled_lines(layer, size, psm):
    # Keep all bounding boxes in the original image's pixel coordinates.
    scale = min(2, 2400 / max(size))
    width, height = (max(1, round(side * scale)) for side in size)
    prepared = ImageOps.autocontrast(layer).resize((width, height), Image.Resampling.LANCZOS)
    return [
        Line(line.text, tuple(
            round(coordinate * original / prepared_side)
            for coordinate, original, prepared_side in zip(line.box, size * 2, (width, height) * 2)
        ))
        for line in read_lines(prepared, psm)
    ]


def center_y(box):
    return (box[1] + box[3]) / 2


def split_candidates(lines):
    keys = [fold(line.text) for line in lines]
    numbers = [(line, match) for line, key in zip(lines, keys) if (match := MONEY.fullmatch(key))]
    for label, key in zip(lines, keys):
        priority = total_priority(key, allow_variants=True)
        if not priority and key in {"tong", "tong t"}:
            # A truncated total label needs a nearby payment label as context.
            label_height = label.box[3] - label.box[1]
            for neighbor, neighbor_key in zip(lines, keys):
                offset = center_y(neighbor.box) - center_y(label.box)
                nearby_label = (0 < offset <= 2 * label_height
                                and abs(neighbor.box[0] - label.box[0]) <= label_height)
                prefix = " ".join(neighbor_key.split()[:2])
                if nearby_label and SequenceMatcher(None, "tien can", prefix).ratio() >= 0.86:
                    priority = 1
                    break
        if not priority or TOTAL_MONEY.search(key):
            continue
        nearby = []
        for value_line, match in numbers:
            height = max(label.box[3] - label.box[1], value_line.box[3] - value_line.box[1])
            offset = center_y(value_line.box) - center_y(label.box)
            if (value_line.box[0] - label.box[2] >= height
                    and -0.65 * height <= offset <= 1.1 * height and amount(match) >= 1000):
                nearby.append((abs(offset), -value_line.box[0], value_line, amount(match)))
        if nearby:
            _, _, value_line, value = min(nearby, key=lambda item: item[:2])
            yield priority, value, label, value_line


def confirm_digits(gray, line, value):
    import pytesseract

    x0, y0, x1, y1 = line.box
    padding = max(2, round((y1 - y0) / 5))
    crop = gray.crop((max(0, x0 - padding), max(0, y0 - padding),
                      min(gray.width, x1 + padding), min(gray.height, y1 + padding)))
    crop = ImageOps.autocontrast(crop.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=0)))
    crop = crop.resize((crop.width * 4, crop.height * 4), Image.Resampling.LANCZOS)
    crop = ImageOps.expand(crop, border=12, fill=255)
    text = pytesseract.image_to_string(
        crop, lang="vie+eng", config="--psm 7 -c tessedit_char_whitelist=0123456789.,"
    ).strip()
    match = MONEY.fullmatch(text)
    return match is not None and amount(match) == value


def remove_background(layer):
    return ImageChops.subtract(layer, layer.filter(ImageFilter.GaussianBlur(12)), offset=240)


def recover_total_from_color(image, gray):
    # Blue ink is darker in the red channel. Verify its digits against the original luminance.
    if "R" not in image.getbands():
        return None, None
    contrast = remove_background(image.getchannel("R"))
    lines = scaled_lines(contrast, image.size, 6)
    value, index = total_line(lines)
    if index is None:
        return None, None
    source = lines[index]
    if total_priority(fold(source.text)) < 3:
        return None, None

    left, top, right, bottom = source.box
    for number in scaled_lines(contrast, image.size, 11):
        match = MONEY.fullmatch(fold(number.text))
        if (match and amount(match) == value
                and (left + right) / 2 <= number.box[0] < number.box[2] <= right
                and top <= center_y(number.box) <= bottom and confirm_digits(gray, number, value)):
            return value, source
    return None, None


def recover_total(image):
    gray = ImageOps.grayscale(image)
    contrast = remove_background(gray)
    votes = {}
    for layer, psm in ((gray, 6), (contrast, 6), (gray, 4)):
        lines = scaled_lines(layer, image.size, psm)
        value, index = total_line(lines, allow_variants=True)
        if index is not None:
            if value in votes:
                return value, votes[value]
            votes[value] = lines[index]

    verified = {}
    for layer in (contrast, gray):
        lines = scaled_lines(layer, image.size, 11)
        for priority, value, label, value_line in split_candidates(lines):
            if value not in votes and not confirm_digits(gray, value_line, value):
                continue
            bounds = (label.box[0], min(label.box[1], value_line.box[1]),
                      value_line.box[2], max(label.box[3], value_line.box[3]))
            source = Line(f"{label.text} {value_line.text}", bounds)
            verified[value] = max(verified.get(value, (0, None)), (priority, source),
                                  key=lambda result: result[0])
    if verified:
        best = max(priority for priority, _ in verified.values())
        winners = [(value, source) for value, (priority, source) in verified.items() if priority == best]
        if len(winners) == 1:
            return winners[0]
        return None, None
    return recover_total_from_color(image, gray)


def read_receipt(image):
    lines = read_lines(image)
    fields = fields_with_sources(lines)
    if fields["total_vnd"][0] is None:
        fields["total_vnd"] = recover_total(image)
    return lines, fields
