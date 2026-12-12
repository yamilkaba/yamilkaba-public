#functions used by download_wrds_parallel. they live in their own file because the worker processes (windows starts them from scratch) must be able to import them
#keep this file in the same folder as download_wrds_parallel.py
import io
import os
import time
import shutil
import pyarrow as pa
import pyarrow.csv as pc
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


#postgres type of a column -> its type in the saved parquet file. these are the types the earlier download (pandas, one chunk at a time) gave,
#so files keep the same types (tested 2026-12-11 on 1,000,000 rows of crsp_a_stock.stkdlysecuritydata: same types, every cell equal)
#a postgres type not in this list is saved as text, and the table's message names those columns
d_pg_types = {'smallint': pa.int64(), 'integer': pa.int64(), 'bigint': pa.int64(),
              'numeric': pa.float64(), 'double precision': pa.float64(), 'real': pa.float64(),
              'date': pa.timestamp('us'), 'timestamp without time zone': pa.timestamp('us'),
              'character varying': pa.large_string(), 'character': pa.large_string(), 'text': pa.large_string(),
              'boolean': pa.bool_()}


def table_columns(conn, v_schema, v_table):
    #the columns of a wrds table and their postgres types, in the table's order (the order of SELECT *)
    df_cols = conn.raw_sql(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = '{v_schema}' AND table_name = '{v_table}' ORDER BY ordinal_position")
    return list(df_cols.itertuples(index=False, name=None))


#postgres short type names (what a query's result reports) -> the names table_columns gives
d_pg_short = {'int2': 'smallint', 'int4': 'integer', 'int8': 'bigint', 'numeric': 'numeric', 'float8': 'double precision', 'float4': 'real',
              'date': 'date', 'timestamp': 'timestamp without time zone', 'varchar': 'character varying', 'bpchar': 'character', 'text': 'text', 'bool': 'boolean'}


def query_columns(conn, v_sql):
    #the columns of a query and their postgres types, read without running it (LIMIT 0 returns no rows)
    raw = conn.connection.connection.driver_connection
    with raw.cursor() as cur:
        cur.execute(f"SELECT * FROM ({v_sql}) AS q LIMIT 0")
        l_cols = []
        for d in cur.description:
            ti = raw.adapters.types.get(d.type_code)
            v_name = ti.name if ti is not None else str(d.type_code)
            l_cols.append((d.name, d_pg_short.get(v_name, v_name)))
    raw.commit()
    return l_cols


class CopyStream(io.RawIOBase):
    #the bytes postgres sends for COPY ... TO STDOUT, read like a file, so pyarrow reads them while they arrive
    def __init__(self, cp):
        self.it = iter(cp)
        self.buf = b''

    def readable(self):
        return True

    def readinto(self, b):
        while not self.buf:
            try:
                self.buf = bytes(next(self.it))
            except StopIteration:
                return 0
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        return n


def group_memory_mb(v_workers, v_mem_share=0.9, v_base_gb=0.75):
    #memory each worker may give to the rows waiting for a row group, in MB: v_mem_share of the memory available now, split over the workers,
    #less v_base_gb per worker for the libraries and the block being read (measured 2026-12-11: peak 1.03 GB with 0.29 GB of waiting rows, 32 MB blocks)
    import psutil
    return max(0.0, (psutil.virtual_memory().available * v_mem_share / v_workers - v_base_gb * 1e9) / 2**20)


def copy_to_parquet(conn, v_sql, l_cols, p_part, v_compression='zstd', v_block_mb=32, v_group_rows=1_048_576, v_group_mb=None, f_progress=None):
    #runs the query v_sql on wrds and writes its rows to the parquet file p_part (how it works and what the settings change: SKILL.md or README.md, 'How a table comes down')
    #two separate sizes: rows are read v_block_mb MB of csv text at a time, and written in row groups of exactly v_group_rows rows (the last group has the rest).
    #rows of a block that do not fill a group wait in memory for the next block
    #memory cap: v_group_mb = MB the waiting rows may take (group_memory_mb), None = no cap. the memory of one row is measured on each block (widest so far),
    #and a group gets fewer rows than v_group_rows only when v_group_rows rows would take more than v_group_mb (wide tables, little free memory):
    #then the most rows that fit, in steps of 16,384 rows, at least 16,384
    #returns rows written, columns saved as text, and the rows per group used
    #how: postgres sends the rows as csv text (COPY ... TO STDOUT), and pyarrow's csv reader (compiled code, several threads) turns the text into columns.
    #no python object is made per value, which is what limited the earlier download to one cpu core
    #l_cols: (column, postgres type) of the query's columns, in order. the types come from postgres, not from the values
    #missing values: postgres writes a missing value as an empty field without quotes, and only that is read as missing.
    #text such as NA stays text (crsp flag columns use it); pyarrow's default would have read NA as missing
    sch = pa.schema([(c, d_pg_types.get(v_type, pa.large_string())) for c, v_type in l_cols])
    #types the csv reader parses to; dates are parsed as dates, then cast to the saved type with the rest
    d_csv = {c: pa.date32() if v_type == 'date' else pa.string() if sch.field(c).type == pa.large_string() else sch.field(c).type for c, v_type in l_cols}
    opt_conv = pc.ConvertOptions(column_types=d_csv, null_values=[''], strings_can_be_null=True, quoted_strings_can_be_null=False, true_values=['t'], false_values=['f'])
    raw = conn.connection.connection.driver_connection
    v_rows = 0
    writer = pq.ParquetWriter(p_part, sch, compression=v_compression)
    try:
        with raw.cursor() as cur:
            with cur.copy(f"COPY ({v_sql}) TO STDOUT (FORMAT csv, HEADER)") as cp:
                reader = pc.open_csv(io.BufferedReader(CopyStream(cp), buffer_size=1 << 20), read_options=pc.ReadOptions(block_size=v_block_mb << 20), convert_options=opt_conv)
                l_wait, v_wait = [], 0 #rows read but not written yet, and how many
                v_row_bytes = 0 #memory of one row, widest block so far
                v_group = v_group_rows #rows per group, lowered by the memory cap when needed
                for batch in reader:
                    t_block = pa.Table.from_batches([batch]).cast(sch)
                    l_wait.append(t_block)
                    v_wait += batch.num_rows
                    if v_group_mb is not None and batch.num_rows > 0:
                        v_row_bytes = max(v_row_bytes, t_block.nbytes / batch.num_rows)
                        v_fit = int(v_group_mb * 2**20 / v_row_bytes) // 16_384 * 16_384
                        v_group = min(v_group, v_group_rows, max(16_384, v_fit))
                    while v_wait >= v_group:
                        t_wait = pa.concat_tables(l_wait)
                        writer.write_table(t_wait.slice(0, v_group), row_group_size=v_group)
                        t_rest = t_wait.slice(v_group)
                        l_wait, v_wait = [t_rest], t_rest.num_rows
                    v_rows += batch.num_rows
                    if f_progress is not None:
                        f_progress(v_rows)
                if v_wait > 0:
                    writer.write_table(pa.concat_tables(l_wait), row_group_size=v_group)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        writer.close()
    return v_rows, [c for c, v_type in l_cols if v_type not in d_pg_types], v_group


def download_share(args):
    #one task per worker: its own list of tables, downloaded one after the other with one wrds connection, closed at the end even after an error
    #each table is written to <table>.parquet.part by copy_to_parquet and renamed to .parquet only when complete, so an unfinished download never looks finished
    v_worker, v_username, l_tables, v_block_mb, v_group_rows, v_group_mb, v_compression, p_progress = args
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
            p_out.parent.mkdir(parents=True, exist_ok=True)
            #chunk files left by the earlier download method are removed
            p_parts = p_out.with_name(p_out.stem + '.parts')
            if p_parts.exists():
                shutil.rmtree(p_parts)
            v_t0 = time.time()
            v_rows = 0
            try:
                l_cols = table_columns(conn, v_schema, v_table)
                f_progress = lambda n: Path(p_progress, f"worker{v_worker}.txt").write_text(f"{i} tables done | now {v_schema}.{v_table}: {n} rows")
                v_rows, l_text, v_group = copy_to_parquet(conn, f"SELECT * FROM {v_schema}.{v_table}", l_cols, p_part, v_compression, v_block_mb, v_group_rows, v_group_mb, f_progress)
                if v_rows == 0:
                    p_part.unlink()
                    v_status, v_msg = 'error', 'no rows, nothing saved'
                else:
                    p_part.replace(p_out)
                    v_status, v_msg = 'ok', '; '.join(([f"saved as text (postgres type not in d_pg_types): {l_text}"] if l_text else []) +
                                                      ([f"row groups of {v_group:,} rows (memory cap {v_group_mb / 1024:.1f} GB)"] if v_group < v_group_rows else []))
            except Exception as e:
                v_status, v_msg = 'error', f"{type(e).__name__}: {str(e)[:500]}"
                #the .part file stays, so an unfinished download never looks finished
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
