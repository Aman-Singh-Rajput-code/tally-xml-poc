import sqlite3
import requests
import xml.etree.ElementTree as ET

DB_NAME = "tally_live.db"


def get_tally_data():

    xml_request = """
    <ENVELOPE>
     <HEADER>
      <VERSION>1</VERSION>
      <TALLYREQUEST>Export</TALLYREQUEST>
      <TYPE>Data</TYPE>
      <ID>Day Book</ID>
     </HEADER>

     <BODY>
      <DESC>
       <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
       </STATICVARIABLES>
      </DESC>
     </BODY>
    </ENVELOPE>
    """

    response = requests.post(
        "http://localhost:9000",
        data=xml_request,
        headers={"Content-Type": "text/xml"}
    )

    xml_data = response.text
    xml_data = xml_data.replace("&#4;", "")

    return xml_data


def create_table():

    conn = sqlite3.connect("tally_live.db")

    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS vouchers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        voucher_number TEXT,
        voucher_type TEXT,
        voucher_date TEXT,
        party_name TEXT,
        narration TEXT,
        ledger_name TEXT,
        amount REAL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()

import re
def save_to_db(xml_data):

    xml_data = re.sub(r"&#\d+;", "", xml_data)

    root = ET.fromstring(xml_data)

    conn = sqlite3.connect(DB_NAME)

    cur = conn.cursor()

    vouchers = root.findall(".//VOUCHER")

    for voucher in vouchers:

        voucher_no = voucher.findtext("VOUCHERNUMBER")
        voucher_type = voucher.findtext("VOUCHERTYPENAME")
        voucher_date = voucher.findtext("DATE")
        party_name = voucher.findtext("PARTYNAME")
        narration = voucher.findtext("NARRATION")

        ledgers = voucher.findall(".//ALLLEDGERENTRIES.LIST")

        for ledger in ledgers:

            ledger_name = ledger.findtext("LEDGERNAME")
            amount = ledger.findtext("AMOUNT")

            cur.execute("""
            INSERT INTO vouchers
            (
                voucher_number,
                voucher_type,
                voucher_date,
                party_name,
                narration,
                ledger_name,
                amount
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                voucher_no,
                voucher_type,
                voucher_date,
                party_name,
                narration,
                ledger_name,
                amount
            ))

    conn.commit()
    conn.close()


if __name__ == "__main__":

    create_table()

    xml_data = get_tally_data()

    save_to_db(xml_data)

    print("Live Tally data imported successfully.")