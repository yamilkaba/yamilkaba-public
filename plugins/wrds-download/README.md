# WRDS download skill

A Claude Code skill and Python programs to get WRDS tables (CRSP, Compustat, IBES, Fama-French, any WRDS schema) as parquet files with your own WRDS account, or to use the WRDS data you already have. `SKILL.md` holds the instructions Claude follows. This folder holds no WRDS data.

## What you need
- **A WRDS account** with access to the tables you want. Access depends on your institution's subscriptions.
- **Python** 3.14.8 with these packages. The programs were tested with the versions below; other versions may work:

  | package | version | used for |
  |---|---|---|
  | `wrds` | 3.5.0 | connecting to WRDS |
  | `pandas` | 3.0.6 | tables |
  | `pyarrow` | 26.0.0 | writing parquet |
  | `psutil` | 7.2.2 | memory log during the parallel download |
  | `sqlalchemy` | 2.1.4 | used by `wrds` |
  | `psycopg[binary]` | 3.3.6 | the PostgreSQL driver used by `sqlalchemy` |

  `wrds` 3.5.0 asks for older `pandas` (< 2.3) and `sqlalchemy` (< 2.1) and for `psycopg2-binary`. To keep newer versions, install it without its requirements and add the rest yourself:
  ```
  pip install --no-deps wrds
  pip install pandas pyarrow psutil sqlalchemy "psycopg[binary]"
  ```
  This works with newer pandas: the downloads ran with pandas 3.0.6. `sqlalchemy` must be 2.1 or newer, because from 2.1 it connects with `psycopg` (version 3), so `psycopg2-binary` is not needed. A plain `pip install wrds pyarrow psutil` (older pandas, psycopg2) was not tested with these programs.
- **Claude Code**, to use it as a skill: install it as a plugin, or put this folder in your skills folder, e.g. `~/.claude/skills/wrds-download/`. The programs also run on their own, from a terminal or as notebooks (Jupytext percent format).

## The programs are templates
Copy `scripts/` and `lists/` into your own project folder, keeping the two folders side by side, and run and edit them there: an update of the skill replaces its folder. The programs find the example lists through the folder above them.

## Setup (once per computer)
Your settings and your data stay outside this skill's folder, because an update of the skill replaces the folder. Settings go in the settings folder `~/.wrds-download` (to use another folder, set the environment variable `WRDS_DOWNLOAD_HOME` to it); tables go to your own data folder.

1. Copy `config_example.json` to `config.json` in the settings folder and fill it in:
   - `data_root`: your data folder, any folder you choose.
   - `path_pattern`: where each table goes inside `data_root`, with `{top}`, `{schema}` and `{table}`. The default is `{top}/{schema}/{table}.parquet` (e.g. `crsp/crsp_a_stock/stkdlysecuritydata.parquet`); set it to the structure you already use.
   - `max_workers`: most WRDS connections a download uses at once (5).
   - `spare_connections`: connections kept free so `terminate_connections.py` can always connect (2).

2. Your WRDS username is never written in the programs. They take it from the environment variable `WRDS_USER`, else from the file `~/.wrds` (one line with your username), else from the pgpass file the `wrds` package saves (`~/.pgpass`; on Windows `%APPDATA%\postgresql\pgpass.conf`). If you have used WRDS from Python on this computer, nothing is needed; otherwise set `WRDS_USER` or write `~/.wrds`. The username is the name you sign in with on the WRDS website, not your email address; if you are not sure, sign in at https://wrds-www.wharton.upenn.edu/login/ to check it.
3. Run `scripts/terminate_connections.py` once yourself. `wrds` asks for your password and offers to save it in a pgpass file; say yes, so the other programs connect without asking.

## How a table comes down, and the settings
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

## Files
| file | what it is |
|---|---|
| `SKILL.md` | instructions for Claude: rules, finding the data you already have, downloading |
| `config_example.json` | settings template, copied to `~/.wrds-download/config.json` |
| `lists/` | example lists of tables to download, one `schema.table` per line; `schema.table = path` saves a table to a file you choose. Example: `lists/ipo_table.txt`. Your own lists go in `~/.wrds-download/lists/` |
| `scripts/download_wrds_parallel.py` | downloads a list of tables in parallel (with `download_wrds_worker.py`) |
| `scripts/download_table.py` | one table into a dataframe, optional row limit |
| `scripts/download_query.py` | the result of a query, saved as parquet (example: the first close of each permno, for the ipo-table skill) |
| `scripts/wrds_libraries.py` | lists every table your account can see, saved as `df_wrds_tables.parquet` in `data_root` |
| `scripts/wrds_settings.py` | finds your username, settings and lists (used by the other programs) |
| `scripts/terminate_connections.py` | lists your open WRDS connections; terminates those idle more than 10 minutes (dry run by default) |

## Changes
- 0.1.2 (2026-12-11): the programs are templates: copy scripts and lists into your own project and run them there; download_wrds_parallel.py prints the plan by default (v_plan_only=True); the WRDS username is the website sign-in name, not the email address; the README says the versions were tested and others may work; config.json, ~/.wrds, the pgpass file and list files are read with or without a byte-order mark (utf-8-sig); faster download: WRDS sends the rows as csv (COPY) and pyarrow turns them into columns, so the network sets the speed instead of one CPU core (1,000,000 daily rows in 9 s instead of 46 s; same types and values); new download_query.py downloads the result of a query (example: the first close of each permno for ipo-table); two settings in download_wrds_parallel.py and download_query.py: v_block_mb (MB of csv turned into columns at a time, sets memory) and v_group_rows (rows per row group, default 1,048,576, sets the file): the daily stock file is 4.08 GB instead of 4.55 GB; default v_block_mb 32 (peak 1.0 GB per worker on the daily stock file); SKILL.md and README.md explain how a table comes down, the settings, and how to use less memory; memory cap: rows per group are lowered for a table only when its waiting rows would not fit in v_mem_share (0.9) of the memory available, split over the workers
- 0.1.1 (2026-12-10): the skill description names its author, Yamil Kaba
- 0.1.0 (2026-12-08): first version
