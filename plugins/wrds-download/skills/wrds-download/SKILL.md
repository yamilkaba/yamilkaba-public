---
name: wrds-download
description: Yamil Kaba's way of getting WRDS data (CRSP, Compustat, IBES, Fama-French, any WRDS schema) for a project, either from files the person already has or by downloading tables to parquet with the person's own WRDS account. Use it whenever a task needs a WRDS table, opens a WRDS connection, downloads WRDS data (also in parallel), or has to check whether the person's own files hold the data a project needs, even under other names or layouts.
---

# Getting WRDS data

Programs are in `scripts\` next to this file, in Jupytext percent format: they run from the terminal or as a notebook. What the person needs to install and set up is in `README.md`.

## Rules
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
2. The username: if the person has used WRDS from Python on this computer, the pgpass file already has it and nothing is needed. Otherwise they set the environment variable `WRDS_USER`, or write their username in `~/.wrds`.
3. The person runs `scripts\terminate_connections.py` once in their own terminal. `wrds` asks for the password and offers to save it in a pgpass file: say yes, so later programs connect without asking. (`pip install --no-deps wrds` if the package is missing.)
4. WRDS sets a connection limit per user. The download reads it from WRDS each time (`pg_roles.rolconnlimit`); it is never written into the code.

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
1. Write the tables in a list file `<name>.txt` in the `lists` folder of the settings folder (the person's own lists; the program looks there first, then in this skill's `lists` folder, which holds examples), one `schema.table` per line, with its own file after `=` when `path_pattern` does not fit (example: `lists\ipo_table.txt`). `df_wrds_tables.parquet` in `data_root` lists every table the account can see (made by `scripts\wrds_libraries.py`): search it for table names instead of querying WRDS.
2. Set `v_list` to the list name. Run with `v_plan_only=True` first (1 connection, 2 queries): it prints the connections already open, the limit read from WRDS, the size of each table, the workers and the estimated time. Show the plan and get the person's yes.
3. Run with `v_plan_only=False`.
   - Workers = the smaller of `max_workers` and (limit from WRDS − `spare_connections` − connections already open). One connection per worker.
   - Tables are sorted largest first and split so the workers end about together.
   - Each table streams in chunks of 100,000 rows, each chunk saved to its own file in `<table>.parts`, then written into `<table>.parquet.part`, renamed to `.parquet` when complete. Memory holds one chunk at a time.
   - Column types: pandas types each chunk from its own values, and gives an empty column the type `string`. So one column's type is chosen over all chunks where it has a value (pandas' own `pd.concat` rule); a column empty in every chunk keeps chunk 1's type. A column with text in one chunk and numbers in another makes the table an error: its chunk files stay in `<table>.parts` to look at, and no final file is written. Failed tables are reported, not retried.
   - Tables already on disk are skipped unless `v_refresh=True`. Logs go to `<data_root>\download_log\<timestamp>\`.
   - At the end it checks that the open connections are back to the number before the run.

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
