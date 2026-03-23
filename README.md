# Composer Extraction & Normalization Tool

## Overview

This project provides a Python-based solution for extracting and normalizing composer names from structured metadata.

It processes input data from CSV files, applies strict parsing and validation rules, and outputs clean and standardized composer datasets. The tool is designed to filter out invalid or non-person entries and ensure high data quality for further processing and analysis.

---

## Features

- Strict extraction of composer names from metadata fields  
- Validation to ensure only real person names are retained  
- Normalization of names (e.g., "Last, First" → "First Last")  
- Filtering of invalid, noisy, or non-relevant data  
- Support for large datasets  
- CSV-based input and output for easy integration  

---

## How It Works

1. Reads metadata from a CSV file  
2. Extracts composer names using pattern-based parsing  
3. Applies strict validation rules to remove invalid entries  
4. Normalizes valid names into a consistent format  
5. Outputs clean and structured CSV files  

---

## Usage

```bash
python3 extract_composers.py --input input_file.csv
