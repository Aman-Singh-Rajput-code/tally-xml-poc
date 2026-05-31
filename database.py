"""
database.py
===========
Handles all SQLite interactions for the Tally XML POC.

Responsibilities
----------------
1. Create (or re-use) the SQLite database file and the `vouchers` table.
2. Insert parsed voucher records in a single atomic transaction.
3. Query summary statistics (total count, total amount, average amount).

Design notes
------------
* Uses the standard library `sqlite3` — no external dependencies.
* The module is intentionally stateless: every public function opens and
  closes its own connection so it remains safe to call from multiple
  contexts or test environments.
* The DB file path is configurable so unit tests can use an in-memory DB
  (`:memory:`) without touching the file system.

Public API
----------
    init_db(db_path)          → None
    insert_vouchers(records, db_path)  → int   (rows inserted)
    fetch_summary(db_path)    → dict
"""

import sqlite3
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SQL statements — kept together for easy maintenance
# ---------------------------------------------------------------------------

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS vouchers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_date   TEXT    NOT NULL,          -- ISO 8601 (YYYY-MM-DD)
    party_name     TEXT    NOT NULL,
    voucher_number TEXT    NOT NULL UNIQUE,   -- Tally voucher numbers are unique
    amount         REAL    NOT NULL,
    inserted_at    TEXT    DEFAULT (datetime('now'))   -- audit timestamp (UTC)
);
"""

_INSERT_SQL = """
INSERT OR IGNORE INTO vouchers (voucher_date, party_name, voucher_number, amount)
VALUES (:voucher_date, :party_name, :voucher_number, :amount);
"""
# INSERT OR IGNORE: if the same voucher_number is processed twice (e.g. re-run),
# the duplicate is silently skipped rather than raising an IntegrityError.

_SUMMARY_SQL = """
SELECT
    COUNT(*)   AS total_vouchers,
    SUM(amount)  AS total_amount,
    AVG(amount)  AS avg_amount
FROM vouchers;
"""


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def init_db(db_path: str = "tally_data.db") -> None:
    """
    Initialise the SQLite database and create the `vouchers` table if it
    does not already exist.

    Args:
        db_path: File system path for the SQLite database.
                 Use ':memory:' for an in-memory database (testing).

    Raises:
        sqlite3.DatabaseError: On any database-level error.
    """
    logger.info("Initialising database at '%s' …", db_path)
    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")   # better concurrent write safety
            conn.execute(_CREATE_TABLE_SQL)
            conn.commit()
        logger.info("Table `vouchers` is ready.")
    except sqlite3.DatabaseError as exc:
        logger.error("Database initialisation failed: %s", exc)
        raise


def insert_vouchers(records: list, db_path: str = "tally_data.db") -> int:
    """
    Insert a list of voucher dicts into the `vouchers` table.

    Each dict must contain the keys:
        voucher_date, party_name, voucher_number, amount

    Args:
        records : List of dicts produced by xml_parser.parse_vouchers().
        db_path : Path to the SQLite database file.

    Returns:
        Number of rows actually inserted (duplicates are ignored).

    Raises:
        sqlite3.DatabaseError: On any database-level error.
        ValueError           : If `records` is empty.
    """
    if not records:
        raise ValueError("insert_vouchers() received an empty records list.")

    logger.info("Inserting %d record(s) into the database …", len(records))
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.executemany(_INSERT_SQL, records)
            conn.commit()
            rows_inserted = cursor.rowcount
    except sqlite3.DatabaseError as exc:
        logger.error("Bulk insert failed: %s", exc)
        raise

    # sqlite3 returns -1 for executemany when rows_affected is unknown in some
    # Python versions; fall back to len(records) in that edge case.
    if rows_inserted < 0:
        rows_inserted = len(records)

    logger.info("Inserted %d new row(s) (duplicates skipped).", rows_inserted)
    return rows_inserted


def fetch_summary(db_path: str = "tally_data.db") -> dict:
    """
    Return aggregate statistics over the entire `vouchers` table.

    Args:
        db_path: Path to the SQLite database file.

    Returns:
        dict with keys:
            total_vouchers (int),
            total_amount   (float),
            avg_amount     (float)

    Raises:
        sqlite3.DatabaseError: On any database-level error.
    """
    logger.info("Fetching summary statistics …")
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row          # access columns by name
            row = conn.execute(_SUMMARY_SQL).fetchone()
    except sqlite3.DatabaseError as exc:
        logger.error("Summary query failed: %s", exc)
        raise

    summary = {
        "total_vouchers": int(row["total_vouchers"] or 0),
        "total_amount"  : float(row["total_amount"]   or 0.0),
        "avg_amount"    : float(row["avg_amount"]      or 0.0),
    }
    logger.debug("Summary: %s", summary)
    return summary
