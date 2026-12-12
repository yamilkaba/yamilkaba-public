---
name: wrds-download
description: Yamil Kaba's way of getting WRDS data (CRSP, Compustat, IBES, Fama-French, any WRDS schema) for a project, either from files the person already has or by downloading tables to parquet with the person's own WRDS account. Use it whenever a task needs a WRDS table, opens a WRDS connection, downloads WRDS data (also in parallel), or has to check whether the person's own files hold the data a project needs, even under other names or layouts.
---

# Getting WRDS data

Programs are in `scripts\` next to this file, in Jupytext percent format: they run from the terminal or as a notebook. What the person needs to install and set up is in `README.md`.

## Rules
- The programs are templates. Never run or edit them in this skill's folder: an update of the skill replaces the folder. Copy `scripts\` and `lists\` into the person's own project first, keeping the two folders side by side (the programs find the example lists through the folder above them). Run and edit the copies.
- Nothing runs on WRDS without the person's clear yes. Say first how many connections and queries the run will use.
- Never type the person's WRDS password. The first connection on a computer asks for it: the person runs it themselves (see Settings).
- Never write the person's WRDS username in a program or a shared file. The programs find it when they run (`scripts\wrds_settings.py`): the environment variable `WRDS_USER`, else `~/.wrds`, else the pgpass file the `wrds` package saves.
- Nothing the person sets or downloads goes into this skill's folder: an update of the skill replaces the folder. Settings live in the settings folder (`~/.wrds-download`, or the folder in the environment variable `WRDS_DOWNLOAD_HOME`); tables go to the person's data folder.
- Close every connection: `conn.close()` in a `finally` block, in every program, test and worker.
- Keep test queries to the minimum. Tests write to a scratch folder, never to the data folder.
- After a run, report what ran, how many connections were opened, and that they are closed.

## Settings (once per computer)
1. Copy `config_example.json` from this folder to `config.json` in the settings folder (`~/.wrds-download`, or `$WRDS_DOWNLOAD_HOME`) and fill it in with the person:
   - `data_root`: the person's data folder, where downloaded tables go. Any folder they choose, outside this skill's folder.
   - `path_pattern`: where each table goes inside `data_root`, following the person's own structure (see Layout).
   - `max_workers`: most connections a download uses at once (5).
   - `spare_connections`: connections kept free so `terminate_connections.py` can always connect (2).
2. The username: if the person has used WRDS from Python on this computer, the pgpass file already has it and nothing is needed. Otherwise they set the environment variable `WRDS_USER`, or write their username in `~/.wrds`. The username is the name they sign in with on the WRDS website, not their email address; if they are not sure, they check it by signing in at https://wrds-www.wharton.upenn.edu/login/.
3. The person runs `scripts\terminate_connections.py` once in their own terminal. `wrds` asks for the password and offers to save it in a pgpass file: say yes, so later programs connect without asking. (`pip install --no-deps wrds` if the package is missing.)
4. The scripts read `config.json`, `~/.wrds`, the pgpass file and the list files as UTF-8 with or without a byte-order mark (three invisible bytes that Windows PowerShell 5.1 and older Notepad put at the start of a file), so a file saved with any editor works: never re-save or rewrite one to remove the mark.
5. WRDS sets a connection limit per user. The download reads it from WRDS each time (`pg_roles.rolconnlimit`); it is never written into the code.

## 1. Does the person already have the data?
A project that needs WRDS data says what it needs by content: which data, the columns it reads, the years it must cover. Names and layouts differ between people, so match the content, not the file name.
1. Look in `data_root` for the table, where the person's structure (Layout below) puts it.
2. Ask the person whether they keep the data elsewhere, under another name or layout. Open each file they point to and check it against what the project needs:
   - the columns, by meaning: e.g. `PERMNO` / `permno`, `date` / `dlycaldt`, `PRC` / `dlyprc` for daily prices; say what each column is taken to be;
   - what the values mean where formats differ: e.g. in old-format CRSP a negative `PRC` is a bid/ask average, not a trade;
   - coverage: years, number of ids, compared with what the project needs; say what is missing, with counts;
   - one example row.
3. Always offer the download as well, with its size and the number of connections. The person decides: use their file, use it and download what is missing, or download the table.
4. What was agreed (file, column matches, gaps) is saved in the project's own settings, not in this skill.

## 2. Downloading tables: `scripts\download_wrds_parallel.py`
1. Write the tables in a list file `<name>.txt` in the `lists` folder of the settings folder (the person's own lists; the program looks there first, then in the copied `lists` folder, which holds the examples shipped with the skill), one `schema.table` per line, with its own file after `=` when `path_pattern` does not fit (example: `lists\ipo_table.txt`). `df_wrds_tables.parquet` in `data_root` lists every table the account can see (made by `scripts\wrds_libraries.py`): search it for table names instead of querying WRDS.
2. Set `v_list` to the list name. Run with `v_plan_only=True` first (1 connection, 2 queries): it prints the connections already open, the limit read from WRDS, the size of each table, the workers and the estimated time. Show the plan and get the person's yes.
3. Run with `v_plan_only=False` (the default is `True`, so a run as shipped only prints the plan).
   - Workers = the smaller of `max_workers` and (limit from WRDS − `spare_connections` − connections already open). One connection per worker.
   - Tables are sorted largest first and split so the workers end about together.
   - How a table comes down, the settings that change memory and file size, and what to do when memory is short: section 4 below.
   - Failed tables are reported, not retried.
   - Tables already on disk are skipped unless `v_refresh=True`. Logs go to `<data_root>\download_log\<timestamp>\`.
   - At the end it checks that the open connections are back to the number before the run.

## 3. A query instead of a whole table: `scripts\download_query.py`
When a project needs only a small result of a big table, the query runs on WRDS and only the result comes down, the same way as a table (1 connection). Set `v_sql` and `p_out` in the program: `p_out` gets its own name, never the name of the whole table, and goes where the person says, following their structure. Say first that it is 1 connection and how long the query may take on WRDS (it has to read the whole table there). Example in the program: the first close of each permno from `crsp_a_stock.stkdlysecuritydata` (40,518 rows in 118 seconds, 2026-12-11, against about 110 million rows and 20 GB for the whole table), which is all the ipo-table skill reads from it.

## 4. How a table comes down, and the settings
`copy_to_parquet` in `scripts/download_wrds_worker.py`, used by `download_wrds_parallel.py` (one call per table, one connection per worker) and `download_query.py`:
1. The column types are read from the table definition on WRDS (1 query; for a query, a `LIMIT 0` run of it).
2. WRDS runs `COPY (SELECT * FROM schema.table) TO STDOUT (FORMAT csv, HEADER)` and sends the rows as csv text while it reads them.
3. pyarrow's csv reader takes `v_block_mb` MB of that text at a time and turns it into columns with the WRDS types: integers int64, numeric and double float64, dates and timestamps timestamp, text large_string, boolean bool; a type not in the list (`d_pg_types`) is saved as text and named in the log message. Only an empty field is a missing value: text such as `NA` (CRSP flag columns) stays text.
4. The columns wait in memory until a group is full: `v_group_rows` rows, unless the memory cap lowers it for this table (below). Then exactly that many rows are written as one row group of `<table>.parquet.part`, compressed with `v_compression`, and their memory is freed. The last group has the rest.
   - **Memory cap:** before the download, the program takes `v_mem_share` (0.9) of the memory available on the computer, splits it over the workers and keeps 0.75 GB of each share for the libraries and the block (`group_memory_mb`). The rest is what the waiting rows of one worker may take. Each table measures the memory of one row on every block (the widest so far). If `v_group_rows` rows fit, nothing changes. If not, the group gets the most rows that fit, in steps of 16,384 rows (at least 16,384), and the log message says so (`row groups of 32,768 rows (memory cap 0.3 GB)`). Example with 18 GB available: 1 worker may hold 15.5 GB, so the daily stock file (0.3 GB per 1,048,576 rows) and even all of `funda` (7.3 GB) keep full groups; 5 workers may hold 2.5 GB each, so `funda` gets groups of 311,296 rows and the daily stock file keeps 1,048,576.
5. When the table is complete, `<table>.parquet.part` is renamed `<table>.parquet`. A download that stopped leaves the `.part` file, so it never looks finished.

No Python object is made per value, so the network sets the speed, not one CPU core: 1,000,000 rows of `crsp_a_stock.stkdlysecuritydata` took 9 seconds, against 46 with the earlier pandas download; the whole table (110 million rows) about 9.5 minutes with 1 connection (2026-12-11). Checked against the earlier pandas download, same rows, types and every cell: the whole daily stock file with 64 and 128 MB blocks (written one group per block, an earlier version of step 4), and 1,000,000 rows with 300,000-row groups (step 4 as above).

**The choices** (`v_...` at the top of `download_wrds_parallel.py` and `download_query.py`; workers in `config.json`):

| setting | default | what it changes |
|---|---|---|
| `v_block_mb` | 32 | MB of csv text turned into columns at a time. Changes memory only: the file and the time stay the same. |
| `v_group_rows` | 1,048,576 | rows per row group of the parquet file (1,048,576 is pyarrow's own largest default). Fewer rows per group: less memory, a slightly bigger file. |
| `v_compression` | `zstd` | parquet compression. |
| `max_workers` (`config.json`) | 5 | tables downloaded at once, one connection each. Memory is per worker: the total is about the peak below times the workers. |
| `v_mem_share` | 0.9 | share of the memory available when the download starts that the workers may use; sets the memory cap above. Lower it when other programs need the memory. |

**Measured** on the whole `crsp_a_stock.stkdlysecuritydata` (110,245,749 rows, 32 columns), 1 worker (2026-12-11):

| `v_block_mb` | rows per group | file | peak memory | time |
|---|---|---|---|---|
| 32 | 1,048,576 | 4.08 GB | 1.0 GB | 571 s |
| 64 | 1,048,576 | 4.08 GB | 1.3 GB | 574 s |
| 128 | 1,048,576 | 4.08 GB | 1.8 GB | 549 s |
| 64 | about 310,000 (one group per block, an earlier version) | 4.55 GB | 0.7 GB | 713 s |

The same rows rewritten with other group sizes: 500,000 rows per group 4.32 GB, about 620,000 rows 4.23 GB.

**Using less memory:**
- The rows waiting for a group take about (memory of one row) x `v_group_rows`, so wide tables need far more than the daily stock file. At 1,048,576 rows (measured from the arrow size of downloaded files): the daily stock file (32 columns) 0.3 GB, Compustat `comp_na_daily_all.fundq` (648 columns) 5.6 GB, `funda` (949 columns) 8.2 GB, each per worker. A table with fewer rows than one group waits whole: `funda` (942,883 rows) about 7.3 GB.
- The memory cap lowers the rows per group by itself when a table would not fit (see step 4). Tested on 200,000 rows of `funda` fed at download speed, no WRDS (2026-12-12): no cap, one group, peak 1.95 GB; cap 300 MB, groups of 32,768 rows, peak 1.31 GB; every cell equal both ways.
- To use less memory still, lower `v_mem_share`, or `v_group_rows` itself: a group is written and freed sooner. For example `131_072` (2 to the power 17) makes the waiting rows of `funda` about 1.0 GB. The file grows a little (see the sizes above).
- Fewer workers (`max_workers`) divides the total.
- `v_block_mb` saves less: from 64 to 32 saved 0.25 GB.
- Below about 0.7 GB per worker was not measured: the libraries and the block itself remain. On a wide table they are more (about 1.0 GB besides the waiting rows in the `funda` test).

Before a download of a wide table (hundreds of columns) or with several workers, show the person the memory line of the plan (memory available, and what each worker's waiting rows may take); if other programs need the memory, offer a lower `v_mem_share`.

## Layout: the person's structure comes first
Before the first download, learn how the person keeps their data, and follow it.
1. List their data folder(s) and open a few files. Describe back the convention you see, with real examples from their disk, e.g. "one folder per database, files named after the table: `crsp\dsf.parquet`, `comp\funda.parquet`". Ask whether that is right.
2. Record it: `path_pattern` in the settings folder's `config.json` with `{top}`, `{schema}` and `{table}` (e.g. `{top}/{table}.parquet`). A table that fits no pattern gets its own file on its list line: `crsp_a_stock.stkdlysecuritydata = crsp/price_mini.parquet` (inside `data_root`, or a full path).
3. Never move or rename the person's files.

Only when the person has no structure yet, recommend this one (the default `path_pattern`, `{top}/{schema}/{table}.parquet`):
- `<top>` = the schema name up to the first `_`; the whole name if there is no `_`.
  - `crsp_a_stock` -> `crsp\crsp_a_stock\stkdlysecuritydata.parquet`
  - `ibes` -> `ibes\ibes\statsum_epsus.parquet`
- `<schema>` and `<table>` are written exactly as on WRDS. Use the schema-level name (`crsp_a_stock`), not the `crsp` / `comp` view schemas.
- CRSP: the projects here use the new format (CIZ), e.g. `stkdlysecuritydata`, not `dsf`.

Downloads are saved as parquet; other formats are not supported by the programs.

## Other programs
- `scripts\download_table.py`: one table into a dataframe, optional row limit for a first look; also shows the table's columns.
- `scripts\wrds_libraries.py`: makes `df_wrds_tables.parquet` (every schema.table the account can see).
- `scripts\terminate_connections.py`: lists the person's open connections; terminates those idle more than 10 minutes (dry run by default).
