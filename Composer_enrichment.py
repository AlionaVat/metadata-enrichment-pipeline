import io
import csv
import time
import os
from pathlib import Path

import pandas as pd
import requests
from requests.auth import HTTPBasicAuth
from requests.exceptions import RequestException, ConnectTimeout, ReadTimeout

# Redacted / configurable values only. Do not hardcode secrets.
API_URL = os.getenv(
    "API_URL",
    "https://example.invalid/digias-api/api/v1/broadcast-notification/enrichment/sunshine-live",
)

API_USERNAME = os.getenv("USERNAME")
API_PASSWORD = os.getenv("PASSWORD")

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "input_tracks.xlsx"
REVIEW_FILE = BASE_DIR / "input_tracks_review.xlsx"

BATCH_SIZE = 5000
MAX_RETRIES = 3
RETRY_SLEEP_SECONDS = 5

TITLE_COL = "Titel"
COMPOSER_COL = "Komponist"
LYRICIST_COL = "Autor Text"
ARTIST_COL = "Interpret"
ISRC_COL = "ISRC"
ID_COL = "Identifikationsnummer"


def normalize(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def ensure_required_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    required = [TITLE_COL, COMPOSER_COL, ARTIST_COL, ISRC_COL]
    for col in required:
        if col not in df.columns:
            df[col] = ""

    if LYRICIST_COL not in df.columns:
        df[LYRICIST_COL] = ""

    if ID_COL not in df.columns:
        df[ID_COL] = ""

    generated_ids = []
    used_ids = set()

    for i, value in enumerate(df[ID_COL], start=1):
        v = normalize(value)
        if not v:
            v = f"row{i}"
        while v in used_ids:
            v = f"{v}_{i}"
        used_ids.add(v)
        generated_ids.append(v)

    df[ID_COL] = generated_ids
    return df


def select_rows_needing_composer(df: pd.DataFrame) -> pd.DataFrame:
    composer_missing = df[COMPOSER_COL].apply(normalize).eq("")
    has_isrc = df[ISRC_COL].apply(normalize).ne("")
    has_title_artist = (
        df[TITLE_COL].apply(normalize).ne("")
        & df[ARTIST_COL].apply(normalize).ne("")
    )

    return df[composer_missing & (has_isrc | has_title_artist)].copy()


def df_to_csv_text(df: pd.DataFrame) -> str:
    send_df = df[[TITLE_COL, COMPOSER_COL, LYRICIST_COL, ARTIST_COL, ISRC_COL, ID_COL]].copy()
    buffer = io.StringIO()
    send_df.to_csv(buffer, index=False, quoting=csv.QUOTE_MINIMAL)
    return buffer.getvalue()


def send_batch(df_batch: pd.DataFrame) -> pd.DataFrame:
    if not API_USERNAME or not API_PASSWORD:
        raise RuntimeError(
            "Missing DIGIAS_USERNAME or DIGIAS_PASSWORD environment variables."
        )

    csv_text = df_to_csv_text(df_batch)
    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            print(f"Attempt {attempt}/{MAX_RETRIES}...")

            response = requests.post(
                API_URL,
                params={"inputFormat": "csv", "outputFormat": "csv"},
                headers={
                    "Content-Type": "text/csv; charset=utf-8",
                    "Accept": "text/csv",
                },
                data=csv_text.encode("utf-8"),
                auth=HTTPBasicAuth(API_USERNAME, API_PASSWORD),
                timeout=(20, 180),
            )

            print(f"HTTP status: {response.status_code}")
            response.raise_for_status()

            return pd.read_csv(io.StringIO(response.text), dtype=str).fillna("")

        except (ConnectTimeout, ReadTimeout) as e:
            last_error = e
            print(f"Timeout on attempt {attempt}: {e}")

        except RequestException as e:
            last_error = e
            print(f"Request failed on attempt {attempt}: {e}")

        if attempt < MAX_RETRIES:
            print(f"Retrying in {RETRY_SLEEP_SECONDS} seconds...")
            time.sleep(RETRY_SLEEP_SECONDS)

    raise RuntimeError(f"Failed after {MAX_RETRIES} attempts: {last_error}")


def merge_composer_only(original_df: pd.DataFrame, response_df: pd.DataFrame) -> pd.DataFrame:
    df = original_df.copy()
    response_df = response_df.copy()

    if COMPOSER_COL not in df.columns:
        df[COMPOSER_COL] = ""

    if "composer_found" not in df.columns:
        df["composer_found"] = ""
    if "old_komponist" not in df.columns:
        df["old_komponist"] = ""
    if "new_komponist" not in df.columns:
        df["new_komponist"] = ""

    response_map = {}
    for _, row in response_df.iterrows():
        row_id = normalize(row.get(ID_COL, ""))
        returned_composer = normalize(row.get(COMPOSER_COL, ""))
        response_map[row_id] = returned_composer

    for idx in df.index:
        old_value = normalize(df.at[idx, COMPOSER_COL])
        row_id = normalize(df.at[idx, ID_COL])

        df.at[idx, "old_komponist"] = old_value

        if old_value:
            df.at[idx, "composer_found"] = "already_present"
            df.at[idx, "new_komponist"] = old_value
            continue

        returned_composer = response_map.get(row_id, "")
        if returned_composer:
            df.at[idx, COMPOSER_COL] = returned_composer
            df.at[idx, "composer_found"] = "yes"
            df.at[idx, "new_komponist"] = returned_composer
        else:
            df.at[idx, "composer_found"] = "no"
            df.at[idx, "new_komponist"] = ""

    return df


def main():
    print(f"Reading Excel: {INPUT_FILE}")
    df = pd.read_excel(INPUT_FILE, dtype=str).fillna("")
    df = ensure_required_columns(df)

    total_rows = len(df)
    print(f"Total rows in Excel: {total_rows}")

    if total_rows == 0:
        print("Input Excel is empty.")
        return

    rows_to_send = select_rows_needing_composer(df)
    rows_needing_lookup = len(rows_to_send)

    print(f"Rows needing composer lookup: {rows_needing_lookup}")

    if rows_needing_lookup == 0:
        print("No rows need composer lookup.")
        df.to_excel(REVIEW_FILE, index=False)
        print(f"Saved review file: {REVIEW_FILE}")
        return

    result_batches = []

    for start in range(0, rows_needing_lookup, BATCH_SIZE):
        end = min(start + BATCH_SIZE, rows_needing_lookup)
        batch_df = rows_to_send.iloc[start:end].copy()

        print(f"Sending batch rows {start + 1} to {end} of {rows_needing_lookup}...")
        result_df = send_batch(batch_df)
        result_batches.append(result_df)

    response_df = pd.concat(result_batches, ignore_index=True)
    reviewed_df = merge_composer_only(df, response_df)

    found_count = (reviewed_df["composer_found"] == "yes").sum()
    already_present_count = (reviewed_df["composer_found"] == "already_present").sum()
    not_found_count = (reviewed_df["composer_found"] == "no").sum()

    print("Saving review Excel...")
    reviewed_df.to_excel(REVIEW_FILE, index=False)

    print(f"Done. Review file saved as: {REVIEW_FILE}")
    print(f"Total rows: {total_rows}")
    print(f"Rows needing lookup: {rows_needing_lookup}")
    print(f"Composer found by provider: {found_count}")
    print(f"Composer already present: {already_present_count}")
    print(f"Composer not found: {not_found_count}")


if __name__ == "__main__":
    main()
