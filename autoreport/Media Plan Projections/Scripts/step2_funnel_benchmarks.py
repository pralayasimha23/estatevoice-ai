import sqlite3
import pandas as pd
import os

# Database path inside 02_Database_and_Data
script_dir = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(script_dir, "..", "Database and Data", "marketing_data.db")

conn = sqlite3.connect(db_path)

sql = """
SELECT 
    Month,
    Project,
    Channel_Group,
    ROUND(SUM(Actual_Spends), 0) AS Spend,
    ROUND(SUM(Actual_Leads), 0) AS Leads,
    ROUND(SUM(Actual_Valid_Leads), 0) AS Valid_Leads,
    ROUND((SUM(Actual_Valid_Leads) * 100.0) / NULLIF(SUM(Actual_Leads), 0), 1) AS Validity_Pct,
    ROUND(SUM(Actual_Spends) / NULLIF(SUM(Actual_Leads), 0), 0) AS CPL,
    ROUND(SUM(Actual_Spends) / NULLIF(SUM(Actual_Valid_Leads), 0), 0) AS CPVL,
    ROUND(SUM(Actual_Site_Visits), 0) AS Site_Visits,
    ROUND((SUM(Actual_Site_Visits) * 100.0) / NULLIF(SUM(Actual_Valid_Leads), 0), 1) AS SV_Pct,
    ROUND(SUM(Actual_Sales), 1) AS Sales,
    ROUND((SUM(Actual_Sales) * 100.0) / NULLIF(SUM(Actual_Site_Visits), 0), 1) AS Closure_Pct
FROM monthly_actuals
WHERE Month IN ('2026-07', '2026-08', '2026-09')
  AND Project = 'On Cloud 33'
  AND Channel_Group IN ('Google Ads', 'Meta Ads', 'Portals & Aggregators', 'Channel Partners (CP)')
GROUP BY Month, Project, Channel_Group
ORDER BY Channel_Group ASC, Month ASC;
"""

df_funnel = pd.read_sql_query(sql, conn)
conn.close()

print("\n" + "="*80)
print("RECENT 3-MONTH FUNNEL BENCHMARKS (JUL, AUG, SEP) - ON CLOUD 33")
print("="*80)
print(df_funnel.to_string(index=False))

output_path = os.path.join(script_dir, "..", "Database and Data", "Funnel_Benchmarks_3Months.xlsx")
df_funnel.to_excel(output_path, index=False)
print(f"\nSaved output to: {output_path}")
