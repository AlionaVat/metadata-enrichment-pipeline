# Excel to PostgreSQL Composer Loader

## Overview

This project provides a Python-based command-line tool for ingesting Excel data into a PostgreSQL database with built-in normalization and validation of composer (or similar) fields.

It reads structured data from Excel files, cleans and standardizes text values, handles missing or unknown entries, and loads the data into a database table. After insertion, it performs validation checks to ensure data quality and consistency.

---

## Features

- Import data directly from Excel (`.xlsx`) into PostgreSQL  
- Automatic normalization of text fields  
- Detection and handling of unknown/missing values  
- Validation of a target column (e.g., `Komponist`)  
- Chunked inserts for large datasets  
- Optional table replacement or append mode  
- Post-load data quality checks (counts of valid vs unknown entries)  
- Configurable strict validation against expected values  

---

## How It Works

1. Reads data from an Excel file  
2. Detects the target column (e.g., `Komponist`)  
3. Identifies and flags unknown or invalid values  
4. Normalizes all fields to text format  
5. Loads the data into PostgreSQL using SQLAlchemy  
6. Runs a validation query to verify:
   - Total rows  
   - Unknown/empty values  
   - Valid entries  

---

## Usage

```bash
python3 excel_to_postgres_loader.py \
  --excel input_file.xlsx \
  --conn postgresql+psycopg2://sample_user:sample_password@localhost:5432/sample_db
