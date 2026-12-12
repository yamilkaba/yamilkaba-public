# IPO table

Builds the IPO table: each SDC IPO deal linked to its CRSP permno, its row in Jay Ritter's IPO file, and the values read from its SEC prospectus.

## What you need
- Your own SDC IPO download (LSEG Workspace with SDC; the lseg-sdc skill makes it) and CRSP tables (a WRDS account; the wrds-download skill makes them).
- **Python** 3.14.8 with these packages. The programs were tested with the versions below; other versions may work:

  | package | version | used for |
  |---|---|---|
  | `pandas` | 3.0.6 | tables |
  | `pyarrow` | 26.0.0 | parquet |
  | `duckdb` | 1.5.6 and 2.0.1 | joins on large parquet files |
  | `numpy` | 2.5.4 | arrays |
  | `rapidfuzz` | 3.14.6 | name scores |
  | `fuzzywuzzy` | 0.18.0 (with `python-Levenshtein` 0.27.5) | name scores |
  | `cleanco` | 2.3 | company names without legal endings |
  | `threadpoolctl` | 3.7.0 | one thread per worker |
  | `requests` | 2.34.2 | only `prep_ritter_download` (Ritter's file) and `prep_sec_prospectus_download` (SEC route) |
- **Claude Code**, to use it as a skill (`SKILL.md`): install it as a plugin, or put this folder in your skills folder. The programs also run on their own, from a terminal or as notebooks (Jupytext percent format).

## The programs are templates
Copy `code\` into your own project folder and `data\` into your own data folder, and run them there: an update of the skill replaces its folder. Every program starts with a cell marked "change accordingly" that holds the author's folders and files. Before the first run, set them to your own files and folders. Paths are set only in that top cell.

The person may keep the data under other names or layouts. Match each input by what it holds (the table below), not by its name; check its columns and the years it covers, and show one row. Always offer to make a missing input with the skill named below; the person decides.

Run every program from the copied `code\` folder, for example `python jupytext_py\step0_1_merge_sdc_crsp.py`. The notebooks in `code\` are made from the `.py` files.

`step0_1_merge_sdc_crsp`, `step3_match_ritter`, `prep_sec_prospectus_download` and `prep_prospectus_read` run in parallel on all the cores of your computer (`os.cpu_count()`). To use fewer, write a number in the top cell: `v_nw=8` or `v_nproc = 8`.

## Programs and their inputs
| program | inputs | output |
|---|---|---|
| `prep_ritter_download` (only for a newer Ritter file) | Ritter's `IPO-age.xlsx`: page https://site.warrington.ufl.edu/ritter/ipo-data/, file https://site.warrington.ufl.edu/ritter/files/IPO-age.xlsx (1 request). The sheet name (`1975-2025`) changes when a year is added | `ritter_ipo_age_<date>.parquet` |
| `step0_1_merge_sdc_crsp` | SDC IPO download, one row per deal (lseg-sdc skill, request `ipo_table.json`); CRSP security info history (`crsp_a_stock.stksecurityinfohist`, wrds-download skill) | step 0 and step 1 tables |
| `step2_one_deal_per_permno` | step 0 and 1; `hand_fixes\ipo_permno_exceptions.parquet`; CRSP daily stock file (`crsp_a_stock.stkdlysecuritydata`), or the first-close file made by wrds-download's `download_query.py` (one row per permno: `permno`, `dlycaldt`, `dlyprc`; same results), only the first close of each permno); CRSP security info history | step 2 table |
| `step3_match_ritter` | step 0 and 2; Ritter file (`ritter_ipo_age_20261109.parquet`, shared); `hand_fixes\ipo_ritter_fixes`, `ipo_recommendation_none`, `ipo_ritter_info_wrong`; CRSP security info history | step 3 table |
| `prep_sec_prospectus_download`, `prep_prospectus_read` (SEC route, not needed) | the SEC filings and documents (7.5 GB). The shared `sdc_ipo_prospectus_read_20261202.parquet` replaces both | prospectus values |
| `step4_prospectus_table` | step 0, 2 and 3; `sdc_ipo_prospectus_read_20261202.parquet` (shared); `hand_fixes\ipo_prospectus_fixes.parquet`; CRSP security info history; CRSP-Compustat link table (`crsp_a_ccm.ccmxpf_lnkhist`) | step 4 table: the IPO table (45 columns), and its data dictionary `sdc_ipo_step4_<date>_dictionary.parquet` (one row per column: source, SDC item code, description, type, deals with a value) |
| `step5_extra_sdc_items` (optional) | step 4 and its dictionary; SDC extra items by deal number (lseg-sdc skill, request `ipo_table_extra.json`); for the descriptions, the lseg-sdc item table `~/.lseg-sdc\catalog\sdc_ni_items_<date>.parquet` (set its date in `p_catalog`; without it the dictionary has the item codes only) | step 4 table with 35 more SDC items (80 columns) and its dictionary `sdc_ipo_step4_extra_<date>_dictionary.parquet`; with `v_csv = True` also both as csv, zipped together |

## What is shared and what is not
- Shared: the code, and in `data\` the hand fix tables, the prospectus values read from the SEC filings, and Ritter's file. These keep identifiers only: the SDC deal number, the CRSP permno, Ritter's own columns and values read from the SEC filings. The hand fix reasons say what kind of fix each is, without the SDC or CRSP values behind it.
- Not shared (licensed): the SDC downloads and the CRSP tables. Each person makes them with their own LSEG and WRDS accounts.
- The prospectus values cover the 7,669 deals with a filing in the 2026-12-02 build. Deals that are not in it get no prospectus values.

## Changes
- 0.2.3 (2026-12-11): works with DuckDB 2.0 (fetchall instead of fetchone, which 2.0 removed; tested with 1.5.6 and 2.0.1, same tables); the programs with workers use all the cores of the computer (os.cpu_count()), set a number in the top cell to use fewer; the README says the versions were tested and others may work; step2 can read a first-close file (one row per permno, about 40,500 rows, from wrds-download download_query.py) instead of the 20 GB daily stock file, with the same results
- 0.2.2 (2026-12-10): the SKILL.md header reads as valid YAML again (no colon in the description)
- 0.2.1 (2026-12-10): the skill description names its author, Yamil Kaba
- 0.2.0 (2026-12-09): programs renamed by the step they make (step0_1_merge_sdc_crsp, step2_one_deal_per_permno, step3_match_ritter, step4_prospectus_table, step5_extra_sdc_items; prep_ for the Ritter and SEC programs); the IPO table keeps 45 columns, with clearer names (for example recommended_ipo_date, crsp_first_trading_date of the recommended permno, crsp_name at the time of the IPO); steps 4 and 5 write a data dictionary; prospectus reader fixes (digits joined to share counts; SEC filings of another firm); new shared prospectus values
- 0.1.1 (2026-12-08): the paths in the top cells of the programs are SET_ME placeholders, set to your own files and folders before a run
- 0.1.0 (2026-12-08): first version
