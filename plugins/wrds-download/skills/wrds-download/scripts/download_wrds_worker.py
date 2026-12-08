#functions used by download_wrds_parallel. they live in their own file because the worker processes (windows starts them from scratch) must be able to import them
#keep this file in the same folder as download_wrds_parallel.py
import os
import time
import shutil
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path


def assign_tables(l_sizes, v_nw_max, v_node_cap=2_000_000):
    #splits tables (sizes in bytes, sorted largest first) over at most v_nw_max workers so the slowest worker ends as early as possible
    #returns the fewest workers that reach the best end time, the worker of each table (0-based), the slowest worker's bytes, the best possible bytes and whether it is proven optimal
    v_total = sum(l_sizes)
    d_res = {}
    for v_nw in range(1, v_nw_max + 1):
        v_bound = max(l_sizes[0], -(-v_total // v_nw)) #larger of the biggest table and the total divided by the workers
        #quick assignment: each table to the worker with the least load, lowest worker number on a tie
        l_load = [0] * v_nw
        l_assign = []
        for v_size in l_sizes:
            v_w = min(range(v_nw), key=lambda w: (l_load[w], w))
            l_load[v_w] += v_size
            l_assign.append(v_w)
        d_st = {'best': max(l_load), 'assign': l_assign, 'nodes': 0, 'capped': False}
        #search only when the quick assignment does not reach the best possible end time
        if d_st['best'] > v_bound:
            l_load = [0] * v_nw
            l_cur = [0] * len(l_sizes)

            def place(i):
                d_st['nodes'] += 1
                if d_st['best'] == v_bound or d_st['nodes'] > v_node_cap:
                    d_st['capped'] = d_st['nodes'] > v_node_cap
                    return
                if i == len(l_sizes):
                    if max(l_load) < d_st['best']:
                        d_st['best'] = max(l_load)
                        d_st['assign'] = list(l_cur)
                    return
                v_empty_seen = False
                for w in range(v_nw):
                    #empty workers are interchangeable: try only the first one
                    if l_load[w] == 0:
                        if v_empty_seen:
                            continue
                        v_empty_seen = True
                    #a branch that reaches the best found so far cannot do better
                    if l_load[w] + l_sizes[i] >= d_st['best']:
                        continue
                    l_load[w] += l_sizes[i]
                    l_cur[i] = w
                    place(i + 1)
                    l_load[w] -= l_sizes[i]
            place(0)
        v_proven = d_st['best'] == v_bound or (d_st['nodes'] > 0 and not d_st['capped'])
        d_res[v_nw] = (d_st['assign'], d_st['best'], v_bound, v_proven)
    v_min = min(v[1] for v in d_res.values())
    v_nw = min(k for k, v in d_res.items() if v[1] <= v_min)
    return (v_nw,) + d_res[v_nw]


def best_types(l_info):
    #best pandas type per column over all chunks, with pandas' own rule (the one pd.concat uses)
    #only chunks where the column has at least one value take part: pandas types an empty column as string, which says nothing about the column
    #a column empty in every chunk keeps the type of chunk 1
    #returns the types and the columns where chunks with values disagree so much that pandas falls back to object (e.g. text in one chunk, numbers in another)
    #each chunk's types are given as a list of types only (no data); an empty series of each type stands in for the chunk's column
    d_best = {}
    l_conflict = []
    for v_col in l_info[0]['dtypes'].index:
        l_kept = [pd.Series([], dtype=d['dtypes'][v_col]) for d in l_info if d['has'][v_col]]
        if not l_kept:
            d_best[v_col] = l_info[0]['dtypes'][v_col]
            continue
        d_best[v_col] = pd.concat(l_kept).dtype
        if str(d_best[v_col]) == 'object' and any(str(s.dtype) != 'object' for s in l_kept):
            l_conflict.append(v_col)
    return d_best, l_conflict


def download_share(args):
    #one task per worker: its own list of tables, downloaded one after the other with one wrds connection, closed at the end even after an error
    #each table: every chunk is saved to its own file in <table>.parts, the best type per column is chosen over all chunks (best_types),
    #then the chunk files are converted to those types one at a time into <table>.parquet.part, renamed to .parquet only when complete
    #the memory never holds more than one chunk
    v_worker, v_username, l_tables, v_chunksize, v_compression, p_progress = args
    import wrds
    l_res = []
    v_conn_count = None
    conn = None
    try:
        conn = wrds.Connection(wrds_username=v_username)
        #connections of the user right after this one opened (includes this one)
        v_conn_count = int(conn.raw_sql("SELECT count(*) AS n FROM pg_stat_activity WHERE usename = CURRENT_USER")['n'].iloc[0])
        for i, (v_schema, v_table, p_out) in enumerate(l_tables):
            p_out = Path(p_out)
            p_part = p_out.with_name(p_out.name + '.part')
            p_parts = p_out.with_name(p_out.stem + '.parts')
            p_out.parent.mkdir(parents=True, exist_ok=True)
            v_t0 = time.time()
            v_rows = 0
            writer = None
            try:
                #chunk files left by an earlier run that did not finish are removed
                if p_parts.exists():
                    shutil.rmtree(p_parts)
                p_parts.mkdir()
                #date columns come from the table definition
                df_cols = conn.raw_sql(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = '{v_schema}' AND table_name = '{v_table}'")
                l_date_cols = df_cols.loc[df_cols['data_type'].str.contains('date|timestamp', case=False, na=False), 'column_name'].tolist()
                #server-side cursor: wrds sends the rows in chunks instead of all at once. postgres only allows it inside a transaction, so autocommit is switched off meanwhile
                conn.connection.rollback()
                conn.connection.execution_options(isolation_level="READ COMMITTED", stream_results=True)
                it_chunks = conn.raw_sql(f"SELECT * FROM {v_schema}.{v_table}", date_cols=l_date_cols, chunksize=v_chunksize, return_iter=True)
                #1 each chunk to its own file, with the types pandas gives it. kept in memory per chunk: which columns have a value and the list of types, never the chunk's data
                #(a 0-row slice of the chunk is not used: it shares the chunk's memory, and keeping one per chunk kept every chunk in memory)
                l_info = []
                for df_chunk in it_chunks:
                    if len(df_chunk) == 0:
                        continue
                    df_chunk.to_parquet(p_parts / f"chunk{len(l_info) + 1:05d}.parquet", index=False, compression=v_compression)
                    l_info.append({'has': df_chunk.notna().any(), 'dtypes': df_chunk.dtypes.copy()})
                    v_rows += len(df_chunk)
                    del df_chunk
                    Path(p_progress, f"worker{v_worker}.txt").write_text(f"{i} tables done | now {v_schema}.{v_table}: {v_rows} rows")
                conn.connection.rollback()
                conn.connection.execution_options(isolation_level="AUTOCOMMIT", stream_results=False)
                if not l_info:
                    v_status, v_msg = 'error', 'no rows, nothing saved'
                else:
                    #2 best type per column over all chunks
                    d_best, l_conflict = best_types(l_info)
                    if l_conflict:
                        #chunk files stay in <table>.parts for inspection, no final file
                        v_status, v_msg = 'error', f"columns with different kinds of values in different chunks (pandas gives object): {l_conflict}"
                    else:
                        #3 chunk files converted to the best types and written to one file, one chunk at a time
                        Path(p_progress, f"worker{v_worker}.txt").write_text(f"{i} tables done | now {v_schema}.{v_table}: {v_rows} rows, writing final file")
                        for p_chunk in sorted(p_parts.glob('chunk*.parquet')):
                            df_chunk = pd.read_parquet(p_chunk).astype(d_best)
                            t_chunk = pa.Table.from_pandas(df_chunk, preserve_index=False, schema=None if writer is None else writer.schema)
                            if writer is None:
                                writer = pq.ParquetWriter(p_part, t_chunk.schema, compression=v_compression)
                            writer.write_table(t_chunk)
                        writer.close()
                        writer = None
                        p_part.replace(p_out)
                        shutil.rmtree(p_parts)
                        v_status, v_msg = 'ok', ''
            except Exception as e:
                v_status, v_msg = 'error', f"{type(e).__name__}: {str(e)[:500]}"
                #the .part file and the chunk files stay, so an unfinished download never looks finished
                if writer is not None:
                    try:
                        writer.close()
                    except Exception:
                        pass
                try:
                    conn.connection.rollback()
                    conn.connection.execution_options(isolation_level="AUTOCOMMIT", stream_results=False)
                except Exception:
                    pass
            l_res.append({'worker': v_worker, 'schema_table': f"{v_schema}.{v_table}", 'status': v_status, 'rows': v_rows,
                          'seconds': round(time.time() - v_t0, 1), 'message': v_msg, 'file': str(p_out)})
            Path(p_progress, f"worker{v_worker}.txt").write_text(f"{i + 1} tables done")
    except Exception as e:
        #the connection itself failed: every table not tried yet is an error
        l_done = {d['schema_table'] for d in l_res}
        for v_schema, v_table, p_out in l_tables:
            if f"{v_schema}.{v_table}" not in l_done:
                l_res.append({'worker': v_worker, 'schema_table': f"{v_schema}.{v_table}", 'status': 'error', 'rows': 0,
                              'seconds': 0.0, 'message': f"connection: {type(e).__name__}: {str(e)[:500]}", 'file': str(p_out)})
    finally:
        if conn is not None:
            conn.close()
    for d in l_res:
        d['conn_count_at_start'] = v_conn_count
        d['pid'] = os.getpid()
    return l_res
