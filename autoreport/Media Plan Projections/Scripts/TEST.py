import os
import sqlite3
import pandas as pd

script_dir = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(script_dir, '..', 'Database and Data', 'marketing_data.db')
output_dir = os.path.join(script_dir, '..', 'Database and Data')

print(f'1. Connecting to database: {os.path.abspath(db_path)}')
conn = sqlite3.connect(db_path)

# Read the complete table
df = pd.read_sql_query('SELECT * FROM monthly_actuals', conn)
conn.close()
print(f'2. Successfully loaded {len(df)} rows from \'monthly_actuals\'.')

# Save to Excel
excel_path = os.path.join(output_dir, 'marketing_data.xlsx')
df.to_excel(excel_path, index=False)
print(f'3. [OK] Excel saved: {os.path.abspath(excel_path)}')

# Save to CSV
csv_path = os.path.join(output_dir, 'marketing_data.csv')
df.to_csv(csv_path, index=False)
print(f'4. [OK] CSV saved  : {os.path.abspath(csv_path)}')
