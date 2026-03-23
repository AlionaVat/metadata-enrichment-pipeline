#!/usr/bin/env python3
import argparse
import csv
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

TARGET_COL = "COMPOSER"
NULL_LIKE = {"", "NULL", "NONE", "N/A", "NA", "-"}

RE_MULTI_SPACE = re.compile(r"\s+")
RE_DASH = re.compile(r"[–—−]")
RE_QUOTES = re.compile(r"[“”„‟«»`´]")
RE_OUTER = re.compile(r'^\s*["\'\(\[]+|["\'\)\]]+\s*$')

def set_safe_field_size_limit():
    try:
        csv.field_size_limit(sys.maxsize)
    except (OverflowError, ValueError):
        csv.field_size_limit(10_000_000)

def norm_ws(s: str) -> str:
    return RE_MULTI_SPACE.sub(" ", s).strip()

def clean_outer(s: str) -> str:
    return RE_OUTER.sub("", s.strip()).strip()

def normalize_for_parsing(s: str) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = RE_QUOTES.sub('"', s)
    s = RE_DASH.sub("-", s)
    return s.strip()

RE_ROLE_ANCHOR = re.compile(r"(?i)(composer|lyricist)(?:\(s\))?\s*[:\-]")
RE_COMPOSER_BLOCK = re.compile(r"\bcomposer\(s\)\s*:\s*", re.IGNORECASE)
RE_LYRICIST_DASH_CUT = re.compile(r"\s*-\s*lyricist.*$", re.IGNORECASE)

RE_EXTRACT_COMPOSER = re.compile(
    r"(?i)composer(?:\(s\))?\s*[:\-]\s*(.+?)(?=(?:composer|lyricist)(?:\(s\))?\s*[:\-]|$)"
)

RE_SPLIT_NAMES = re.compile(r"\s*(?:/|;|\||&|\+|,|\s{2,})\s*")

RE_PERSON_NAME = re.compile(
    r"^[A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÖØ-öø-ÿ'’-]+( [A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){0,3}$"
)

RE_COMPANY_WORDS = re.compile(
    r"(publishing|records|music|gmbh|ltd|inc|llc|edition|verlag|control)",
    re.IGNORECASE,
)

def is_strict_name(s: str) -> bool:
    if not s:
        return False
    s = s.strip()
    if not RE_PERSON_NAME.match(s):
        return False
    if RE_COMPANY_WORDS.search(s):
        return False
    return True

def extract_composers_strict(raw: str) -> List[str]:
    s = normalize_for_parsing(raw)
    if not s:
        return []
    s = clean_outer(s)
    s = re.sub(r"(?i)(?<=\w)(composer(?:\(s\))?\s*[:\-])", r" \1", s)
    s = norm_ws(s)

    if RE_COMPOSER_BLOCK.search(s):
        parts = RE_COMPOSER_BLOCK.split(s, maxsplit=1)
        if len(parts) == 2:
            s = norm_ws(clean_outer(parts[1]))

    if not RE_ROLE_ANCHOR.search(s):
        return [s] if is_strict_name(s) else []

    s = RE_LYRICIST_DASH_CUT.sub("", s).strip()
    names: List[str] = []

    for m in RE_EXTRACT_COMPOSER.finditer(s):
        chunk = (m.group(1) or "").strip()
        for part in RE_SPLIT_NAMES.split(chunk):
            part = norm_ws(clean_outer(part))
            if is_strict_name(part):
                names.append(part)

    seen = set()
    return [n for n in names if not (n.lower() in seen or seen.add(n.lower()))]

def normalize_key(name: str) -> str:
    s = normalize_for_parsing(name)
    s = norm_ws(clean_outer(s))
    if "," in s:
        parts = [p.strip() for p in s.split(",") if p.strip()]
        if len(parts) == 2:
            s = f"{parts[1]} {parts[0]}"
    return s.lower()

def read_single_column_csv(path: Path, colname: str) -> List[str]:
    vals = []
    with path.open("r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        idx = [h.strip().upper() for h in header].index(colname)
        for row in reader:
            if len(row) > idx:
                v = row[idx].strip()
                if v.upper() not in NULL_LIKE:
                    vals.append(v)
    return vals

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--out-clean", default="composer_clean.csv")
    p.add_argument("--out-lookup", default="composer_lookup.csv")
    args = p.parse_args()

    set_safe_field_size_limit()

    raw_values = read_single_column_csv(Path(args.input), TARGET_COL)

    clean_rows = []
    rejected = 0

    for raw in raw_values:
        names = extract_composers_strict(raw)
        if names:
            clean_rows.extend(names)
        else:
            rejected += 1

    with open(args.out_clean, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["composer"])
        for n in clean_rows:
            w.writerow([n])

    orig_counts = Counter(clean_rows)

    with open(args.out_lookup, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["original", "normalized", "count"])
        for orig, c in orig_counts.items():
            w.writerow([orig, normalize_key(orig), c])

    print("Done.")
    print(f"Input rows: {len(raw_values)}")
    print(f"Rejected rows: {rejected}")
    print(f"Extracted composers: {len(clean_rows)}")

if __name__ == "__main__":
    main()
