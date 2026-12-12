# %%
import sys
from pathlib import Path

# %%
#settings of this computer, kept outside the skill folder so an update of the skill does not remove them (wrds_settings.py, in this program's folder):
#the username from $WRDS_USER, ~/.wrds or the pgpass file; the data folder from config.json in ~/.wrds-download
p_skill=Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its scripts folder
sys.path.append(str(p_skill / 'scripts'))
import wrds_settings
import download_wrds_worker
v_username=wrds_settings.wrds_username()
p_root=Path(wrds_settings.load_config()['data_root'])

# %%
#the query and the file its rows go to: change accordingly
#the query runs on wrds and only its result comes back, so a small result of a big table downloads in seconds instead of the whole table
#example: the first close of each permno, which is all the ipo-table skill reads from the crsp daily stock file
#(one row per permno: permno, the first date with a price, that price; about 40,500 rows instead of about 110 million)
v_sql="""
SELECT DISTINCT ON (permno) permno, dlycaldt, dlyprc
FROM crsp_a_stock.stkdlysecuritydata
WHERE dlyprc IS NOT NULL
ORDER BY permno, dlycaldt
"""
#its own name, never the name of a whole table: a file named like the table would look like the whole table. ask the person where it goes
p_out=p_root / 'crsp' / 'crsp_a_stock' / 'stkdlysecuritydata_first_close.parquet'
v_block_mb=32 #MB of the csv text wrds sends that is turned into columns at a time: sets memory, not the file. see README.md, 'How a table comes down'
v_group_rows=1_048_576 #rows in each row group of the parquet file, the last group has the rest. lower it to use less memory (wide tables). see README.md
v_mem_share=0.9 #share of the memory available now that the download may use; rows per group are lowered only when they would not fit. see README.md
v_compression='zstd'

# %%
#1 connection: the columns of the query (LIMIT 0, no rows), then the rows, written to <file>.part and renamed when complete. the connection is closed in finally
import time
import wrds       #if you don't have it: pip install --no-deps wrds
p_out.parent.mkdir(parents=True, exist_ok=True)
p_part = p_out.with_name(p_out.name + '.part')
conn = None
try:
    conn = wrds.Connection(wrds_username=v_username)
    v_t0 = time.time()
    l_cols = download_wrds_worker.query_columns(conn, v_sql)
    v_rows, l_text, v_group = download_wrds_worker.copy_to_parquet(conn, v_sql, l_cols, p_part, v_compression, v_block_mb, v_group_rows, download_wrds_worker.group_memory_mb(1, v_mem_share))
finally:
    if conn is not None:
        conn.close()
p_part.replace(p_out)
print(f"{v_rows} rows in {time.time() - v_t0:.1f} s -> {p_out}")
print('columns and postgres types:', l_cols)
print(f"rows per row group: {v_group:,}" + (" (lowered by the memory cap)" if v_group < v_group_rows else ''))
if l_text:
    print('saved as text (postgres type not in d_pg_types):', l_text)
