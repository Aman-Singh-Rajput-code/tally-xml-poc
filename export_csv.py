# export_csv.py

import sqlite3
import pandas as pd

conn = sqlite3.connect("tally_data.db")

df = pd.read_sql_query(
    "SELECT * FROM vouchers",
    conn
)

df.to_csv(
    "voucher_export.csv",
    index=False
)

print("CSV exported successfully.")