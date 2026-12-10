# WRDS download skill

A Claude Code skill and Python programs to get WRDS tables (CRSP, Compustat, IBES, Fama-French, any WRDS schema) as parquet files with your own WRDS account, or to use the WRDS data you already have. `SKILL.md` holds the instructions Claude follows. This folder holds no WRDS data.

## What you need
- **A WRDS account** with access to the tables you want. Access depends on your institution's subscriptions.
- **Python** 3.14.8 with these packages. The versions below are the ones the programs were run with:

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

## Setup (once per computer)
Your settings and your data stay outside this skill's folder, because an update of the skill replaces the folder. Settings go in the settings folder `~/.wrds-download` (to use another folder, set the environment variable `WRDS_DOWNLOAD_HOME` to it); tables go to your own data folder.

1. Copy `config_example.json` to `config.json` in the settings folder and fill it in:
   - `data_root`: your data folder, any folder you choose.
   - `path_pattern`: where each table goes inside `data_root`, with `{top}`, `{schema}` and `{table}`. The default is `{top}/{schema}/{table}.parquet` (e.g. `crsp/crsp_a_stock/stkdlysecuritydata.parquet`); set it to the structure you already use.
   - `max_workers`: most WRDS connections a download uses at once (5).
   - `spare_connections`: connections kept free so `terminate_connections.py` can always connect (2).

2. Your WRDS username is never written in the programs. They take it from the environment variable `WRDS_USER`, else from the file `~/.wrds` (one line with your username), else from the pgpass file the `wrds` package saves (`~/.pgpass`; on Windows `%APPDATA%\postgresql\pgpass.conf`). If you have used WRDS from Python on this computer, nothing is needed; otherwise set `WRDS_USER` or write `~/.wrds`.
3. Run `scripts/terminate_connections.py` once yourself. `wrds` asks for your password and offers to save it in a pgpass file; say yes, so the other programs connect without asking.

## Files
| file | what it is |
|---|---|
| `SKILL.md` | instructions for Claude: rules, finding the data you already have, downloading |
| `config_example.json` | settings template, copied to `~/.wrds-download/config.json` |
| `lists/` | example lists of tables to download, one `schema.table` per line; `schema.table = path` saves a table to a file you choose. Example: `lists/ipo_table.txt`. Your own lists go in `~/.wrds-download/lists/` |
| `scripts/download_wrds_parallel.py` | downloads a list of tables in parallel (with `download_wrds_worker.py`) |
| `scripts/download_table.py` | one table into a dataframe, optional row limit |
| `scripts/wrds_libraries.py` | lists every table your account can see, saved as `df_wrds_tables.parquet` in `data_root` |
| `scripts/wrds_settings.py` | finds your username, settings and lists (used by the other programs) |
| `scripts/terminate_connections.py` | lists your open WRDS connections; terminates those idle more than 10 minutes (dry run by default) |

## Changes
- 0.1.1 (2026-12-10): the skill description names its author, Yamil Kaba
- 0.1.0 (2026-12-08): first version
