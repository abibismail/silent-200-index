# Exporter: crashes when REPORT_DB is missing from the environment (the agent's tool runner drops env).
import csv
import os
import sqlite3
import sys

db = sqlite3.connect(os.environ["REPORT_DB"])  # KeyError → exit 1, stdout empty
w = csv.writer(sys.stdout)
w.writerow(["id", "sku", "qty"])
w.writerows(db.execute("SELECT id, sku, qty FROM orders"))
