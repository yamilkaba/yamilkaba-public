# %%
import sys
import json
import pandas as pd
from pathlib import Path

# %%
#settings of this computer, kept outside the skill folder so an update of the skill does not remove them (wrds_settings.py, in this program's folder):
#the username from $WRDS_USER, ~/.wrds or the pgpass file; the data folder and download settings from config.json in ~/.wrds-download
p_skill=Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its scripts folder
sys.path.append(str(p_skill / 'scripts'))
import wrds_settings
v_username=wrds_settings.wrds_username()

# %%
#table to download: change accordingly (wrds_libraries lists the schema.table you have access to)
v_schema="crsp_a_stock"
v_table="stocknames_v2"
l_date_cols=['namedt', 'nameenddt', 'securitybegdt', 'securityenddt'] #columns to convert to date format (the table comes with them as text). leave as [] if none
v_limit=None #number of rows to download. None = all rows. try a small number first (e.g. 1000) for big tables

# %%
#connect, download the table and its column descriptions, close the connection
#the queries run inside try and the close inside finally, so the connection is closed even when a query fails
import wrds       #if you don't have it: !pip install --no-deps wrds
conn = wrds.Connection(wrds_username=v_username) #say yes to pgpass file and it will remember your password if you pass the username
try:
    #no LIMIT clause when v_limit is None
    v_limit_sql = f"LIMIT {int(v_limit)}" if v_limit is not None else ""
    #the dataframe is named after the table: stocknames_v2 -> df_stocknames_v2
    v_df_name = f"df_{v_table}"
    globals()[v_df_name] = conn.raw_sql(
        f"""
        SELECT *
        FROM {v_schema}.{v_table}
        {v_limit_sql}
        """,
        date_cols=l_date_cols
    )
    #columns of the table with type and comment
    df_describe_table = conn.describe_table(v_schema, v_table)
finally:
    conn.close()
print(f"{v_schema}.{v_table} -> {v_df_name}: {globals()[v_df_name].shape}")

# %%
globals()[v_df_name].head()

# %%
df_describe_table
