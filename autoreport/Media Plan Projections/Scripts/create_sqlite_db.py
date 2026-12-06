import sqlite3
import pandas as pd
import os

# File paths
csv_path = r"C:\Users\prala\Downloads\For learning\All_Months_Marketing_Data_2026.csv"
db_path = r"C:\Users\prala\Downloads\For learning\marketing_data.db"

# Check CSV exists
if not os.path.exists(csv_path):
    raise FileNotFoundError(f"CSV not found: {csv_path}")

# Load CSV
df = pd.read_csv(csv_path)

# Create database connection (creates DB file if missing)
conn = sqlite3.connect(db_path)

# Create SQL table and insert CSV data automatically
df.to_sql(
    "monthly_actuals",
    conn,
    if_exists="replace",
    index=False
)

# Verify table and row count
cursor = conn.cursor()
cursor.execute("SELECT COUNT(*) FROM monthly_actuals")
print("Database:", db_path)
print("Table: monthly_actuals")
print("Rows inserted:", cursor.fetchone()[0])

conn.close()

print("Database, SQL table, and data created successfully!")