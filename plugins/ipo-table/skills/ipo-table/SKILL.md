---
name: ipo-table
description: Yamil Kaba's IPO table, which links each SDC IPO deal to its CRSP permno, its row in Jay Ritter's IPO file, and the values read from its SEC prospectus (price, shares, symbol, exchange). Use it when a person wants the IPO table, wants IPO deals linked to CRSP permnos or to Ritter's IPO file, or wants to rebuild the IPO linking with their own SDC and CRSP data. Needs the person's own SDC download (lseg-sdc skill) and CRSP tables (wrds-download skill).
---

# IPO table

The programs in `code\` of this skill's folder build the table in steps; `README.md` has the table of programs and the inputs each one reads, described by what they hold. `data\` holds the shared inputs: the hand fix tables, the prospectus values read from the SEC filings, and Ritter's IPO file.

## Rules
- The programs are templates. Never run or edit them in this skill's folder: an update of the skill replaces the folder. Copy them into the person's own project first (Setup).
- Nothing runs without the person's yes. Before a run, say what the program reads and writes and how long it takes. Times on the author's computer (16 workers): `step0_1_merge_sdc_crsp` 17 s, `step2_one_deal_per_permno` 31 s, `step3_match_ritter` 67 s, `step4_prospectus_table` 3 s.
- Never move or rename the person's files.
- Workers: `step0_1_merge_sdc_crsp`, `step3_match_ritter`, `prep_sec_prospectus_download` and `prep_prospectus_read` use all the cores of the computer (`os.cpu_count()`). If the person wants fewer, set the number in the top cell (`v_nw` or `v_nproc`, for example `v_nw=8`).

## Setup (once per project)
1. Ask where the project's code goes and where its data goes. Follow the person's own folder structure; any folders they choose, outside this skill's folder.
2. Copy `code\` (all of it: the programs import the worker files next to them) into the code folder, and `data\` into the data folder.
3. In each copied program, set the top cell marked "change accordingly" (its paths come as `SET_ME` placeholders; set all of them before any run): the data folder, the input files found in the next step, and `v_outputfile` (the date of the person's SDC download; it names the outputs). Paths are set only in that top cell.

## Inputs: find them by content
The person may keep the data under other names or layouts. For each input in the `README.md` table:
1. Look in the person's data folders and ask where they keep it. Open each candidate and check it against what the program reads: the columns by meaning, the years covered, one example row. Say what each column is taken to be and what is missing, with counts.
2. Always offer to make a missing input, and let the person decide:
   - the SDC download: the lseg-sdc skill (`/lseg-sdc:lseg-sdc` when installed as a plugin), request `ipo_table.json`; for `step5_extra_sdc_items`, request `ipo_table_extra.json`;
   - the CRSP tables (security info history, daily stock file, CRSP-Compustat link): the wrds-download skill (`/wrds-download:wrds-download`), list `ipo_table`.
   - the daily stock file: `step2_one_deal_per_permno` reads only the first close of each permno. If the person does not have the daily file, ask whether they want the whole table (about 110 million rows, 20 GB on WRDS) or only the first close of each permno (about 40,500 rows, one query: the example in wrds-download's `download_query.py`). The first-close file gets its own name (for example `stkdlysecuritydata_first_close.parquet`) where the person says, and `p_stock` points to it. Both give the same step 2 tables (tested 2026-12-11).
3. Record what was agreed (file, column matches, gaps) in the top cells of the copied programs.

## Running
From the copied code folder, in order: `step0_1_merge_sdc_crsp`, `step2_one_deal_per_permno`, `step3_match_ritter`, `step4_prospectus_table` (the IPO table). `step5_extra_sdc_items` is optional (35 more SDC items). `prep_sec_prospectus_download` and `prep_prospectus_read` are the SEC route that made the shared prospectus values; they are not needed. `prep_ritter_download` is only for a newer Ritter file (1 request to Ritter's site, with the person's yes).

Deals not in the shared prospectus values (deals after the 2026-12-02 build, or without a filing) get empty prospectus values.
