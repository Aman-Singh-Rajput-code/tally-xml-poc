# check_db.py

import sqlite3

conn = sqlite3.connect("tally_data.db")

cursor = conn.cursor()

cursor.execute(
    """
    SELECT *
    FROM vouchers
    """
)

rows = cursor.fetchall()

for row in rows:
    print(row)

conn.close()