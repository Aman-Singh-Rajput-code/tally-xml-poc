# Tally XML → SQLite POC

A **production-quality** Python proof-of-concept that demonstrates how to
integrate with Tally ERP's XML API — without needing a live Tally instance.
It simulates the full enterprise integration pipeline using a sample XML file
and a local SQLite database.

---

## Project Structure

```
tally-xml-poc/
├── app.py              ← Orchestrator / entry point
├── xml_parser.py       ← Tally XML → Python dict converter
├── database.py         ← SQLite table creation, insert, and queries
├── sample_tally.xml    ← Realistic mock of a Tally API XML response
├── requirements.txt    ← Dependency list (stdlib only for POC)
└── README.md           ← This file
```

---

## Pipeline

```
sample_tally.xml
      │
      ▼
xml_parser.parse_vouchers()       ← xml.etree.ElementTree
      │
      ▼
List of Python dicts
  { voucher_date, party_name, voucher_number, amount }
      │
      ▼
database.init_db()                ← sqlite3
database.insert_vouchers()
      │
      ▼
tally_data.db  (SQLite file)
      │
      ▼
database.fetch_summary()
      │
      ▼
Console Summary Report
```

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.8 or higher |
| pip | any recent version |

All modules used (`xml.etree.ElementTree`, `sqlite3`, `logging`) are part of
the Python standard library — **no pip install is required for the POC**.

---

## Setup & Execution

### 1. Clone / download the project

```bash
git clone https://github.com/your-org/tally-xml-poc.git
cd tally-xml-poc
```

Or simply copy the folder to your machine.

### 2. (Optional) Create a virtual environment

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

### 3. Run the POC

```bash
python app.py
```

### 4. Expected output

```
====================================================
         TALLY XML → SQLite POC  |  REPORT
====================================================
  Vouchers inserted this run :  10
  Total vouchers in DB       :  10
  Total amount (₹)           :   1,457,451.00
  Average amount (₹)         :     145,745.10
====================================================
  Database file : tally_data.db
  Log file      : tally_poc.log
====================================================
```

### 5. Inspect the database (optional)

```bash
# Using the built-in SQLite CLI
sqlite3 tally_data.db "SELECT * FROM vouchers;"

# Pretty-print columns
sqlite3 -column -header tally_data.db "SELECT * FROM vouchers;"
```

---

## Output Files

| File | Description |
|---|---|
| `tally_data.db` | SQLite database — created on first run |
| `tally_poc.log` | Rotating log file (max 1 MB, 3 backups) |

---

## Running Tests (optional)

```bash
pip install pytest
pytest -v
```

> Place test files in a `tests/` directory. The `database.py` module
> supports `':memory:'` as the `db_path` argument for fast, filesystem-free
> unit tests.

---

## Connecting to a Real Tally XML API

### How Tally's HTTP API works

Tally ERP 9 and TallyPrime embed a lightweight HTTP server that listens on
**port 9000** by default. You send a POST request with a Tally XML request
envelope, and Tally returns the data as an XML response.

**Enable in Tally:**
> Gateway of Tally → F12: Configure → Advanced Configuration  
> Set `Enable ODBC Server` = **Yes**, Port = **9000**

### One-line code change

Open `app.py` and find this line inside `main()`:

```python
# POC mode — reads from a local file
xml_text = _load_xml_from_file(SAMPLE_XML_FILE)
```

Replace it with:

```python
# Production mode — fetches from a live Tally instance
xml_text = _load_xml_from_tally_api()
```

Then install the `requests` library:

```bash
pip install requests
```

### What the live request looks like

```python
import requests

TALLY_REQUEST_XML = """
<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>20240101</SVFROMDATE>
          <SVTODATE>20241231</SVTODATE>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>
"""

response = requests.post(
    "http://localhost:9000",
    data=TALLY_REQUEST_XML.encode("utf-8"),
    headers={"Content-Type": "application/xml"},
    timeout=30,
)
xml_text = response.text   # identical shape to sample_tally.xml
```

### Files unchanged when switching to live mode

| File | Changes needed? | Reason |
|---|---|---|
| `xml_parser.py` | ✅ **None** | Works on any XML string — source is irrelevant |
| `database.py` | ✅ **None** | Pure SQLite logic; decoupled from data source |
| `sample_tally.xml` | ✅ **None** | Only used in POC mode |
| `requirements.txt` | ➕ Uncomment `requests` | Only needed for HTTP calls |
| `app.py` | 🔁 **1 line** | Swap `_load_xml_from_file` → `_load_xml_from_tally_api` |

This is the core benefit of the modular architecture: **the parser and
database layer are completely insulated from the data source**.

---

## Architecture Decisions

| Decision | Rationale |
|---|---|
| `xml.etree.ElementTree` | Standard library — zero dependencies, sufficient for well-formed Tally XML |
| `sqlite3` | Zero-config relational DB; swap to PostgreSQL/MySQL with minimal changes to `database.py` |
| `INSERT OR IGNORE` | Idempotent inserts — safe to re-run without creating duplicates |
| Rotating log file | Prevents unbounded disk growth in long-running / scheduled jobs |
| Module-level loggers | Each module prefixes its own name → easy to trace issues |
| `_safe_text()` helper | Defensive parsing — one missing tag never crashes the whole batch |

---

## Extending the POC

| Goal | Where to change |
|---|---|
| Add more XML fields (GST No., Item details) | `xml_parser.py` + `database.py` |
| Schedule daily sync | Wrap `main()` in a cron job or Windows Task Scheduler entry |
| Export to CSV / Excel | Add an `export.py` module; call after `fetch_summary()` |
| REST API over the DB | Add `api.py` using Flask or FastAPI |
| Replace SQLite with PostgreSQL | Update connection string in `database.py`; keep all SQL |

---

## License

MIT — free to use, modify, and distribute.
