"""
xml_parser.py
=============
Responsible for parsing Tally-format XML data into plain Python dictionaries.

This module is intentionally decoupled from the data *source*:
  - In POC mode  → caller passes raw XML text read from a local file.
  - In production → caller passes raw XML text fetched from Tally's HTTP API
                    (localhost:9000).  No changes needed here.

Public API
----------
    parse_vouchers(xml_text: str) -> list[dict]

Each returned dict has exactly these keys (matching the DB schema):
    {
        "voucher_date"   : str   (YYYY-MM-DD),
        "party_name"     : str,
        "voucher_number" : str,
        "amount"         : float
    }
"""

import xml.etree.ElementTree as ET
import logging
from datetime import datetime

# Module-level logger — inherits the root logger configured in app.py
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_date(raw: str) -> str:
    """
    Convert Tally's compact date format (YYYYMMDD) to ISO 8601 (YYYY-MM-DD).

    Args:
        raw: Date string exactly as it appears in the XML, e.g. '20240401'.

    Returns:
        ISO-formatted date string, e.g. '2024-04-01'.

    Raises:
        ValueError: if the string cannot be parsed as YYYYMMDD.
    """
    try:
        return datetime.strptime(raw.strip(), "%Y%m%d").strftime("%Y-%m-%d")
    except ValueError as exc:
        logger.error("Cannot parse date '%s': %s", raw, exc)
        raise


def _safe_text(element, tag: str, fallback: str = "") -> str:
    """
    Safely extract the text of a child element.

    Args:
        element : Parent XML element.
        tag     : Tag name of the child to find.
        fallback: Value returned when the child is missing or empty.

    Returns:
        Stripped text content, or *fallback*.
    """
    child = element.find(tag)
    if child is None or child.text is None:
        logger.warning("Tag <%s> not found or empty inside <%s>", tag, element.tag)
        return fallback
    return child.text.strip()


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------

def parse_vouchers(xml_text: str) -> list:
    """
    Parse a Tally XML response string and return a list of voucher dicts.

    The function traverses the path:
        ENVELOPE → BODY → EXPORTDATA → REQUESTDATA → TALLYMESSAGE → VOUCHER

    Vouchers that are missing mandatory fields are skipped with a warning
    so one bad record never aborts the whole batch.

    Args:
        xml_text: Full XML string (from a file or an HTTP response body).

    Returns:
        List of voucher dicts; may be empty if the XML contains no vouchers.

    Raises:
        ET.ParseError : If the XML is malformed and cannot be parsed at all.
    """
    logger.info("Starting XML parsing …")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.error("Malformed XML — cannot parse: %s", exc)
        raise

    vouchers = []

    # Walk every <VOUCHER> node, regardless of namespace attributes on parents
    for msg in root.iter("TALLYMESSAGE"):
        voucher_elem = msg.find("VOUCHER")
        if voucher_elem is None:
            logger.debug("Skipping <TALLYMESSAGE> with no <VOUCHER> child.")
            continue

        # --- Extract raw field values ---
        raw_date   = _safe_text(voucher_elem, "DATE")
        party      = _safe_text(voucher_elem, "PARTYLEDGERNAME")
        vch_number = _safe_text(voucher_elem, "VOUCHERNUMBER")
        raw_amount = _safe_text(voucher_elem, "AMOUNT")

        # --- Validate mandatory fields ---
        if not all([raw_date, party, vch_number, raw_amount]):
            logger.warning(
                "Skipping incomplete voucher (number=%s) — missing required fields.",
                vch_number or "UNKNOWN",
            )
            continue

        # --- Type-convert and sanitise ---
        try:
            iso_date = _parse_date(raw_date)
        except ValueError:
            logger.warning("Skipping voucher %s — invalid date '%s'.", vch_number, raw_date)
            continue

        try:
            amount = float(raw_amount)
        except ValueError:
            logger.warning(
                "Skipping voucher %s — cannot convert amount '%s' to float.",
                vch_number, raw_amount,
            )
            continue

        vouchers.append(
            {
                "voucher_date"  : iso_date,
                "party_name"    : party,
                "voucher_number": vch_number,
                "amount"        : amount,
            }
        )
        logger.debug("Parsed voucher: %s | %s | %.2f", iso_date, vch_number, amount)

    logger.info("Parsing complete — %d valid voucher(s) extracted.", len(vouchers))
    return vouchers
