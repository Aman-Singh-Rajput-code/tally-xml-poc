"""
app.py
======
Entry point for the Tally XML → SQLite POC.

Orchestration flow
------------------
    1. Configure logging (console + rotating file).
    2. Read XML data — from local file (POC) *or* live Tally API (production).
    3. Parse XML into Python dicts            →  xml_parser.parse_vouchers()
    4. Initialise database / create table     →  database.init_db()
    5. Insert parsed records                  →  database.insert_vouchers()
    6. Fetch & print summary report           →  database.fetch_summary()

HOW TO SWITCH TO THE REAL TALLY API
-------------------------------------
Replace the `_load_xml_from_file()` call in main() with
`_load_xml_from_tally_api()`.  Everything else — parser, DB layer,
summary report — stays exactly the same.

See the REAL TALLY API section below for the request format.
"""

import logging
import logging.handlers
import os
import sys

# ── local modules ────────────────────────────────────────────────────────────
import xml_parser
import database

# ── constants ────────────────────────────────────────────────────────────────
SAMPLE_XML_FILE = "sample_tally.xml"   # relative to the script directory
DB_FILE         = "tally_data.db"      # SQLite database output
LOG_FILE        = "tally_poc.log"      # rotating log file

# Tally API settings (used only in production mode)
TALLY_HOST = "http://localhost"
TALLY_PORT = 9000


# ── logging setup ─────────────────────────────────────────────────────────────

def _configure_logging() -> None:
    """
    Set up logging to both stdout and a rotating file.

    Log levels:
        Console  → INFO  (human-friendly progress messages)
        File     → DEBUG (full detail, including per-voucher traces)
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)       # capture everything at root level

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler — INFO and above
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(fmt)

    # Rotating file handler — DEBUG and above (max 1 MB, keep 3 backups)
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=1_048_576, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


logger = logging.getLogger(__name__)


# ── data loading helpers ──────────────────────────────────────────────────────

def _load_xml_from_file(filepath: str) -> str:
    """
    [POC MODE] Read XML text from a local file.

    Args:
        filepath: Path to the sample XML file.

    Returns:
        Raw XML string.

    Raises:
        FileNotFoundError: If the file does not exist.
        IOError          : On any other read error.
    """
    abs_path = os.path.join(os.path.dirname(__file__), filepath)
    logger.info("Loading XML from local file: %s", abs_path)

    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"Sample XML not found: {abs_path}")

    with open(abs_path, "r", encoding="utf-8") as fh:
        content = fh.read()

    logger.info("File loaded — %d bytes.", len(content))
    return content


def _load_xml_from_tally_api() -> str:
    """
    [PRODUCTION MODE] Fetch XML from a live Tally ERP instance.

    Tally exposes an HTTP server on port 9000 (configurable in Tally →
    Gateway of Tally → F12 Configuration → Advanced Configuration).
    You POST a Tally XML request envelope; Tally returns the data as XML.

    The request below asks for all Sales vouchers in the default company.
    Adjust <FROMDATE> / <TODATE> or the VCHTYPE filter as needed.

    Returns:
        Raw XML string from Tally.

    Raises:
        ImportError  : If the `requests` library is not installed.
        requests.exceptions.ConnectionError: If Tally is not running.
        requests.exceptions.HTTPError      : On non-2xx response.

    NOTE: This function is NOT called during POC execution.
          Replace `_load_xml_from_file(SAMPLE_XML_FILE)` in main() with
          `_load_xml_from_tally_api()` to enable it.
    """
    try:
        import requests                     # only needed in production mode
    except ImportError as exc:
        raise ImportError(
            "The 'requests' library is required for live Tally API mode. "
            "Run: pip install requests"
        ) from exc

    # Tally XML request envelope — fetches all Sales vouchers
    tally_request_xml = """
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
    """.strip()

    url = f"{TALLY_HOST}:{TALLY_PORT}"
    logger.info("Fetching XML from Tally API at %s …", url)

    response = requests.post(
        url,
        data=tally_request_xml.encode("utf-8"),
        headers={"Content-Type": "application/xml"},
        timeout=30,
    )
    response.raise_for_status()

    logger.info(
        "Tally API responded — HTTP %s, %d bytes.",
        response.status_code,
        len(response.content),
    )
    return response.text


# ── report printer ─────────────────────────────────────────────────────────────

def _print_summary_report(summary: dict, rows_inserted: int) -> None:
    """
    Print a formatted summary report to the console.

    Args:
        summary      : Dict returned by database.fetch_summary().
        rows_inserted: Count of rows inserted in this run.
    """
    separator = "=" * 52
    print()
    print(separator)
    print("         TALLY XML → SQLite POC  |  REPORT")
    print(separator)
    print(f"  Vouchers inserted this run : {rows_inserted}")
    print(f"  Total vouchers in DB       : {summary['total_vouchers']}")
    print(f"  Total amount (₹)           : {summary['total_amount']:>15,.2f}")
    print(f"  Average amount (₹)         : {summary['avg_amount']:>15,.2f}")
    print(separator)
    print(f"  Database file : {DB_FILE}")
    print(f"  Log file      : {LOG_FILE}")
    print(separator)
    print()


# ── main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Orchestrates the complete POC pipeline.

    Exit codes:
        0 — success
        1 — expected operational error (file not found, bad XML, DB error)
        2 — unexpected / unhandled error
    """
    _configure_logging()
    logger.info("╔══ Tally XML POC — starting ══╗")

    try:
        # ── Step 1: Load XML ──────────────────────────────────────────────
        # POC mode  → read from local file
        # Live mode → replace with _load_xml_from_tally_api()
        xml_text = _load_xml_from_file(SAMPLE_XML_FILE)

        # ── Step 2: Parse XML ─────────────────────────────────────────────
        vouchers = xml_parser.parse_vouchers(xml_text)
        if not vouchers:
            logger.warning("No vouchers were parsed. Check the XML file.")
            sys.exit(1)

        # ── Step 3: Initialise DB ─────────────────────────────────────────
        database.init_db(DB_FILE)

        # ── Step 4: Insert records ────────────────────────────────────────
        rows_inserted = database.insert_vouchers(vouchers, DB_FILE)

        # ── Step 5: Summary report ────────────────────────────────────────
        summary = database.fetch_summary(DB_FILE)
        _print_summary_report(summary, rows_inserted)

        logger.info("╚══ Tally XML POC — completed successfully ══╝")

    except FileNotFoundError as exc:
        logger.error("File error: %s", exc)
        sys.exit(1)

    except Exception as exc:                   # pylint: disable=broad-except
        logger.exception("Unexpected error: %s", exc)
        sys.exit(2)


if __name__ == "__main__":
    main()
