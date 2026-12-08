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
d_config=wrds_settings.load_config()
#df_wrds_tables.parquet (every schema.table this account can see) is saved in the data folder
p_path=Path(d_config['data_root'])

# %%
#connect, list the libraries and their tables, close the connection
#the queries run inside try and the close inside finally, so the connection is closed even when a query fails
import wrds       #if you don't have it: !pip install --no-deps wrds
conn = wrds.Connection(wrds_username=v_username) #say yes to pgpass file and it will remember your password if you pass the username
try:
    #list_libraries only returns the schemas your institution is subscribed to (comp_snapshot for example is not in it)
    l_libraries = conn.list_libraries()
    l_libraries_sql = ", ".join(f"'{v_lib}'" for v_lib in l_libraries)

    #one query for all schemas instead of one list_tables call per library: tables, views, materialized views, foreign tables
    df_wrds_tables1 = conn.raw_sql(f"""
        SELECT n.nspname AS schema, c.relname AS table
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'v', 'm', 'f', 'p')
          AND n.nspname IN ({l_libraries_sql})
        ORDER BY n.nspname, c.relname
    """)
finally:
    conn.close()
df_wrds_tables1['schema_table'] = df_wrds_tables1['schema'] + '.' + df_wrds_tables1['table']
print(f"libraries: {len(l_libraries)} | schema.table rows: {df_wrds_tables1.shape[0]}")
df_wrds_tables1.head()

# %%
#search for something, e.g. any table containing 'dsf' or 'msf'
df_wrds_tables_search = df_wrds_tables1[df_wrds_tables1['table'].str.contains('dsf', case=False)]
print(df_wrds_tables_search)

# %%
df_wrds_tables1.to_parquet(f"{p_path}/df_wrds_tables.parquet", index=False)
