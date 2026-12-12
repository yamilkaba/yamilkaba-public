# %%
import sys
import json
import time
import psutil
import pandas as pd
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, wait

# %%
#download_wrds_worker.py (same folder as this program) holds the functions the worker processes import
sys.path.append(str(Path(__file__).resolve().parent if '__file__' in globals() else Path.cwd()))
import download_wrds_worker

# %%
#settings of this computer, kept outside the skill folder so an update of the skill does not remove them (wrds_settings.py, in this program's folder):
#the username from $WRDS_USER, ~/.wrds or the pgpass file; the data folder and download settings from config.json in ~/.wrds-download
p_skill=Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its scripts folder
sys.path.append(str(p_skill / 'scripts'))
import wrds_settings
v_username=wrds_settings.wrds_username()
d_config=wrds_settings.load_config()
#root folder of the person's data, and where each table goes inside it: path_pattern from config.json in ~/.wrds-download, with {top}, {schema} and {table}
#recommended pattern {top}/{schema}/{table}.parquet, <top> = schema name up to the first _ (whole name if there is none). a line of the list can give its own file instead (see below)
p_root=Path(d_config['data_root'])
v_pattern=d_config['path_pattern']
#list of tables to download: <v_list>.txt in the lists folder of ~/.wrds-download (the person's own lists), else in the skill's lists folder (examples). one schema.table per line (lines starting with # are ignored). change accordingly
v_list='ipo_table'
p_list=wrds_settings.list_file(v_list)
v_max_workers=d_config['max_workers'] #most connections the download uses at once
v_spare_conn=d_config['spare_connections'] #kept free so terminate_connections can always connect
v_mbit=100 #assumed download speed per connection in Mbit/s, only for the time estimate
v_block_mb=32 #MB of the csv text wrds sends that is turned into columns at a time. sets memory, not the file. crsp daily stock file, 1 worker, 1,048,576-row groups (2026-12-11): 32 -> peak 1.0 GB, 64 -> 1.3 GB, 128 -> 1.8 GB, same file and time. how a table comes down and the choices: README.md
v_group_rows=1_048_576 #rows in each row group of the parquet file, the last group has the rest. rows wait in memory until a group is full, then are written and freed: fewer rows = less memory, slightly bigger file. waiting rows at 1,048,576: 0.3 GB for the crsp daily stock file (32 columns), 5.6 GB for comp fundq (648), 8.2 GB for comp funda (949), per worker. to use less memory, lower it (e.g. 131_072): see README.md
v_mem_share=0.9 #share of the memory available when the download starts that the workers may use. rows per group are lowered for a table only when its waiting rows would not fit (see README.md)
v_compression='zstd'
v_refresh=False #False = skip tables whose parquet file already exists. True = download them again
l_only=None #None = whole list. a list of schema.table runs only those (for a test)
v_plan_only=True #True = stop after printing the plan (the default). False = download

# %%
#tables to download from the list file
if __name__ == '__main__':
    l_lines = [v.strip() for v in p_list.read_text(encoding='utf-8-sig').splitlines()]
    l_list = [v for v in l_lines if v and not v.startswith('#')]
    #a line can give its own file after =, e.g. crsp_a_stock.stkdlysecuritydata = crsp/daily_prices.parquet (inside p_root, or a full path)
    df_list1 = pd.DataFrame({'line': l_list})
    df_list1['schema_table'] = df_list1['line'].str.split('=', n=1).str[0].str.strip()
    df_list1['file_given'] = [v.split('=', 1)[1].strip() if '=' in v else None for v in df_list1['line']] #None when the line gives no file (a list without any = line made a column of numbers, 2026-12-08)
    if l_only is not None:
        df_list1 = df_list1[df_list1['schema_table'].isin(l_only)].reset_index(drop=True)
    df_list1[['schema', 'table']] = df_list1['schema_table'].str.split('.', n=1, expand=True)
    df_list1['top'] = df_list1['schema'].str.split('_', n=1).str[0]
    #file of each table: the one given on its line, otherwise path_pattern
    df_list1['file'] = [str(p_root / v_given) if isinstance(v_given, str) and v_given else str(p_root / v_pattern.format(top=v_top, schema=v_schema, table=v_table))
                        for v_given, v_top, v_schema, v_table in df_list1[['file_given', 'top', 'schema', 'table']].itertuples(index=False)]
    df_list1['exists'] = [Path(v).exists() for v in df_list1['file']]
    print(f"tables in list: {len(df_list1)} | already on disk: {df_list1['exists'].sum()} | duplicated lines: {df_list1['schema_table'].duplicated().sum()}")

# %%
#one connection: connections already open (this one not counted) and the size of each table
#size = pg_table_size (table + long text stored apart, no indexes). a view gets the sum of the tables behind it, found through the view's rule, also through views of views
if __name__ == '__main__':
    import wrds
    v_in = ", ".join(f"'{v}'" for v in df_list1['schema_table'])
    conn = wrds.Connection(wrds_username=v_username)
    try:
        v_used = int(conn.raw_sql("SELECT count(*) AS n FROM pg_stat_activity WHERE usename = CURRENT_USER AND pid <> pg_backend_pid()")['n'].iloc[0])
        v_rolconnlimit = int(conn.raw_sql("SELECT rolconnlimit FROM pg_roles WHERE rolname = current_user")['rolconnlimit'].iloc[0])
        df_size1 = conn.raw_sql(f"""
            WITH RECURSIVE dep AS (
                SELECT c.oid AS root, c.oid AS obj, c.relkind
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname || '.' || c.relname IN ({v_in})
                UNION
                SELECT dep.root, c2.oid, c2.relkind
                FROM dep
                JOIN pg_rewrite r ON r.ev_class = dep.obj
                JOIN pg_depend d ON d.objid = r.oid AND d.classid = 'pg_rewrite'::regclass AND d.refclassid = 'pg_class'::regclass
                JOIN pg_class c2 ON c2.oid = d.refobjid
                WHERE dep.relkind = 'v' AND d.refobjid <> dep.obj
            )
            SELECT nr.nspname || '.' || cr.relname AS schema_table, cr.relkind AS relkind_root,
                   SUM(CASE WHEN dep.relkind IN ('r', 'm') THEN pg_table_size(dep.obj) ELSE 0 END) AS bytes,
                   SUM(CASE WHEN dep.relkind IN ('r', 'm') THEN GREATEST(c3.reltuples, 0) ELSE 0 END)::bigint AS rows_est,
                   STRING_AGG(CASE WHEN dep.relkind IN ('r', 'm') AND dep.obj <> dep.root THEN n3.nspname || '.' || c3.relname END, ', ') AS base_tables
            FROM dep
            JOIN pg_class cr ON cr.oid = dep.root JOIN pg_namespace nr ON nr.oid = cr.relnamespace
            JOIN pg_class c3 ON c3.oid = dep.obj JOIN pg_namespace n3 ON n3.oid = c3.relnamespace
            GROUP BY 1, 2
        """)
    finally:
        conn.close()
    df_list2 = df_list1.merge(df_size1, on='schema_table', how='left')
    df_list2['gb'] = df_list2['bytes'] / 1e9
    print(f"connections open before this run: {v_used} | limit in wrds: {v_rolconnlimit} (-1 = no limit) | most workers (config): {v_max_workers}")
    #tables not found on wrds, and tables whose size is unknown (0), should output 0 rows
    print(df_list2.loc[df_list2['bytes'].isna() | (df_list2['bytes'] == 0), ['schema_table', 'relkind_root', 'base_tables']])

# %%
#workers available = the smaller of max_workers and (limit read from wrds - spare - already open). the assignment uses the fewest workers that reach the best end time
#tables are sorted largest first (ties by name), so the assignment is the same on every run with the same sizes
if __name__ == '__main__':
    df_todo1 = df_list2[(~df_list2['exists'] | v_refresh) & df_list2['bytes'].notna()].copy()
    df_todo1['bytes'] = df_todo1['bytes'].astype('int64').clip(lower=1)
    df_todo1 = df_todo1.sort_values(['bytes', 'schema_table'], ascending=[False, True]).reset_index(drop=True)
    v_limit = v_rolconnlimit if v_rolconnlimit > 0 else v_max_workers + v_spare_conn + v_used #-1 in wrds = no limit set: then only max_workers counts
    v_nw_max = min(v_max_workers, v_limit - v_spare_conn - v_used, len(df_todo1))
    if v_nw_max < 1:
        raise SystemExit(f"no connection available: {v_used} open, limit {v_limit}, spare {v_spare_conn}. close connections (terminate_connections) or wait")
    v_nw, l_assign, v_best, v_bound, v_proven = download_wrds_worker.assign_tables(df_todo1['bytes'].tolist(), v_nw_max)
    df_todo1['worker'] = [w + 1 for w in l_assign]

# %%
#the plan: workers, their tables, load in gb and estimated minutes at v_mbit Mbit/s per connection
if __name__ == '__main__':
    df_plan1 = df_todo1.groupby('worker').agg(n_tables=('schema_table', 'size'), gb=('gb', 'sum'), tables=('schema_table', ', '.join)).reset_index()
    df_plan1['est_min'] = df_plan1['gb'] * 8000 / v_mbit / 60
    #memory each worker may give to the rows waiting for a row group: v_mem_share of the memory available now, split over the workers, less 0.75 GB each for the rest
    v_group_mb = download_wrds_worker.group_memory_mb(v_nw, v_mem_share)
    print(f"memory available now: {psutil.virtual_memory().available / 1e9:.1f} GB | rows waiting for a row group may take {v_group_mb / 1024:.1f} GB per worker; a table whose {v_group_rows:,}-row groups would take more gets smaller groups")
    print(f"tables to download: {len(df_todo1)} ({df_todo1['gb'].sum():.2f} GB) | workers available: {v_nw_max} | workers used: {v_nw} | slowest worker {v_best / 1e9:.2f} GB, best possible {v_bound / 1e9:.2f} GB, proven optimal: {v_proven}")
    print(f"estimated time at {v_mbit} Mbit/s: {df_plan1['est_min'].max():.1f} min")
    print(df_plan1[['worker', 'n_tables', 'gb', 'est_min']].round(2).to_string(index=False))
    print(df_todo1[['worker', 'schema_table', 'gb', 'rows_est']].round(3).to_string(index=False))
    if v_plan_only:
        raise SystemExit("plan only (v_plan_only=True): nothing downloaded")

# %%
#one task per worker with its own tables, decided above. each worker opens one connection and closes it at the end, also after an error
#every 30 seconds: progress of each worker. every 10 seconds: memory of the computer and of the workers
if __name__ == '__main__':
    p_log = p_root / 'download_log' / time.strftime('%Y%m%d_%H%M%S')
    p_log.mkdir(parents=True, exist_ok=True)
    l_tasks = []
    for v_w in range(1, v_nw + 1):
        df_w = df_todo1[df_todo1['worker'] == v_w]
        l_tasks.append((v_w, v_username, list(df_w[['schema', 'table', 'file']].itertuples(index=False, name=None)), v_block_mb, v_group_rows, v_group_mb, v_compression, str(p_log)))
    v_t0 = time.time()
    l_mem = []
    with ProcessPoolExecutor(v_nw) as executor:
        l_fut = [executor.submit(download_wrds_worker.download_share, v_task) for v_task in l_tasks]
        v_tick = 0
        while True:
            l_done, l_wait = wait(l_fut, timeout=10)
            l_proc = [p for p in psutil.process_iter(['cmdline', 'memory_info']) if p.info['cmdline'] and any('spawn_main' in v for v in p.info['cmdline'])]
            v_mem = psutil.virtual_memory()
            l_mem.append({'seconds': round(time.time() - v_t0), 'used_pct': v_mem.percent, 'avail_gb': v_mem.available / 1e9,
                          'workers_gb': sum(p.info['memory_info'].rss for p in l_proc if p.info['memory_info']) / 1e9})
            v_tick += 1
            if v_tick % 3 == 0 or not l_wait:
                print(f"{time.time() - v_t0:.0f}s | ram used {v_mem.percent}% | avail {v_mem.available / 1e9:.1f} GB | workers {l_mem[-1]['workers_gb']:.1f} GB")
                for p_file in sorted(p_log.glob('worker*.txt')):
                    print(f"   {p_file.stem}: {p_file.read_text()}")
            if not l_wait:
                break
    df_res1 = pd.DataFrame([d for v_fut in l_fut for d in v_fut.result()])
    df_mem1 = pd.DataFrame(l_mem)
    print(f"done in {time.time() - v_t0:.0f}s | peak ram used {df_mem1['used_pct'].max()}% | peak workers {df_mem1['workers_gb'].max():.1f} GB")

# %%
#connections left after the workers ended (this one not counted). should equal the connections open before the run
if __name__ == '__main__':
    conn = wrds.Connection(wrds_username=v_username)
    try:
        v_used_after = int(conn.raw_sql("SELECT count(*) AS n FROM pg_stat_activity WHERE usename = CURRENT_USER AND pid <> pg_backend_pid()")['n'].iloc[0])
    finally:
        conn.close()
    print(f"connections open before: {v_used} | after: {v_used_after} | connections per worker at start: {sorted(df_res1.groupby('worker')['conn_count_at_start'].first().tolist())}")

# %%
#success % over the tables of this run, and the tables with errors
if __name__ == '__main__':
    df_res2 = df_res1.merge(df_todo1[['schema_table', 'gb', 'rows_est']], on='schema_table', how='left')
    v_ok = (df_res2['status'] == 'ok').mean() * 100
    print(f"success: {v_ok:.0f}% ({(df_res2['status'] == 'ok').sum()} of {len(df_res2)} tables)")
    if v_ok < 100:
        print(df_res2.loc[df_res2['status'] != 'ok', ['worker', 'schema_table', 'message']].to_string(index=False))
    df_res2.to_parquet(f"{p_log}/df_download_log.parquet", index=False)
    df_mem1.to_parquet(f"{p_log}/df_memory_log.parquet", index=False)
