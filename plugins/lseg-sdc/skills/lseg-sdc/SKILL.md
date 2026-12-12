---
name: lseg-sdc
description: Yamil Kaba's workflow for downloading SDC data (new issues, IPOs, deals) from LSEG Workspace with the lseg.data Python library. Use it whenever a task needs SDC or LSEG Workspace data, checks that Workspace is installed, open and signed in, or adds SDC items to a table already downloaded. Covers the step scripts in the scripts folder next to this file and the rules for sending requests to LSEG.
---

# Downloading SDC data from LSEG Workspace

The work is done in steps. Each step is one script in `scripts\`, run in order.

This skill covers what to download from SDC and how, up to one clean table per download. What is done with a download afterwards (joining it to other tables, such as the IPO table or a download of more items) belongs to the project that uses it; every download has `TR_NISdcDealNumber`, the key to join on.

## Rules
- The scripts are templates. Never run or edit them in this skill's folder: an update of the skill replaces the folder. Copy `scripts\`, `catalog\` and `requests\` into the person's own project first, keeping the three folders side by side (the scripts find the example requests through the folder above them). Run and edit the copies.
- No request to LSEG without the user's clear yes. Say how many requests first.
- Steps that only look at this computer (step 1) run without sending anything outside it.
- Scripts are in Jupytext percent format: they run from the terminal or as a notebook.
- Nothing the person sets or makes goes into this skill's folder: an update of the skill replaces the folder. The scripts find their folders through `scripts\lseg_settings.py`:
  - the settings folder `~/.lseg-sdc` (or the folder in the environment variable `LSEG_SDC_HOME`) holds `config.json`, the item tables (`catalog\`, made on each computer, step 1) and the person's own request files (`requests\`);
  - `config.json` has `data_root`, the folder the downloads go to (one subfolder per request). Any folder the person chooses, following their own folder structure.
  - Before the first run: copy `config_example.json` from this folder to the settings folder as `config.json` and fill in `data_root` with the person.
  - A request file that names a file (`deals.file`) gets the person's path.
  - The scripts read `config.json`, the request files and the item lists as UTF-8 with or without a byte-order mark (three invisible bytes that Windows PowerShell 5.1 and older Notepad put at the start of a file), so a file saved with any editor works: never re-save or rewrite one to remove the mark.
- Needs Python with `lseg-data`, `pandas` and `psutil`.
- Needs the LSEG Workspace **desktop app**, installed, open and signed in (the web version alone does not work with `lseg-data`). Download: https://www.lseg.com/en/data-analytics/products/workspace/download-workspace

## Step 1: check that Workspace is installed, open and signed in
Run from the copied `scripts` folder: `python step1_check_workspace.py`. It sends nothing to LSEG and makes no data request.

It does three checks, in order:
1. **Installed:** the app ("Refinitiv Workspace" or "LSEG Workspace") is in the list of installed apps (Windows registry). Gives the install folder.
2. **Open:** programs are running from the install folder.
3. **Signed in:** reads the port from Workspace's port file (`%APPDATA%\Refinitiv\Data API Proxy\.portInUse`) and asks `http://localhost:<port>/api/status`. Signed in = it answers `ST_PROXY_READY`.

Read the last line it prints:

| Last line | What to do |
|---|---|
| `STEP 1 OK \| Workspace is signed in (port ...)` | Go on to step 2. |
| `STEP 1 NOT OK \| Workspace is not installed ...` | The user installs the LSEG Workspace desktop app (https://www.lseg.com/en/data-analytics/products/workspace/download-workspace), opens it and signs in. Run again. |
| `STEP 1 NOT OK \| Workspace is installed but not open ...` | The user opens Workspace and signs in. Run again. |
| `STEP 1 NOT OK \| Workspace is open but not signed in ...` | The user signs in and waits until it has loaded. Run again. If the user just closed Workspace, wait a minute: it takes a while to shut down. |
| `STEP 1 NOT OK \| Workspace answered ... instead of ST_PROXY_READY` | Wait until Workspace has loaded. Run again. |

Show the user the message and wait until they say it is done before running again.

**Troubleshooting (not part of step 1):** if a download fails later although step 1 is OK, one request for one value (for example the name of IBM, `TR.CommonName` for `IBM.N`) shows whether data comes back. It sends a request to LSEG, so only with the user's yes.

**Mac:** the Mac parts of the script are written but not tested.

## Step 2: the user writes the request file (which deals, which items)
There is no script for this step. The user writes one JSON file per download in the `requests` folder of the settings folder (`~/.lseg-sdc\requests\`). The scripts look there first, then in the copied `requests\` folder, which holds the examples shipped with the skill. The working example is `requests\ipo_mandatory.json` (all common stock IPOs with a US or blank listing nation, full history, the 17 items the IPO table needs plus the content set):

```json
{"name": "ipo_mandatory",
 "universe": "equity new issues",
 "date_item": "TR.NIIssueDate",
 "date_from": "1961-12-31",
 "date_to": "2026-12-01",
 "filters": ["TR.NIIsIpo=TRUE", "IN(TR.NISubContentSet,\"EQ_CS\")"],
 "keep": {"TR.NIPrimaryListingNation": ["United States", ""]},
 "items": ["TR.NISdcDealNumber", "TR.NIIssuerCusip9", "...", "TR.NISubContentSet"]}
```

| Field | Meaning |
|---|---|
| `name` | Name of the download. Its data goes to a folder with this name. |
| `universe` | Which SDC list: `equity new issues` now. M&A has its own item list and can be added later. |
| `date_item` | The date that splits the download into windows, for example issue date or filing date. |
| `date_from`, `date_to` | First and last date, `YYYY-MM-DD`. |
| `filters` | Conditions in SDC screen syntax, sent to LSEG. Each one uses an item code, so step 3 can check it. A list item is filtered by its **code**, not its name: content set Common Stock is `IN(TR.NISubContentSet,"EQ_CS")` (`EQ_PR` = Equity Pipeline and Registrations). The code of a list item is asked as a field with `.code`, for example `TR.NISubContentSet.code`. |
| `keep` | Conditions applied after the download (step 6), for what the screen cannot do: a column and the values it keeps; `""` keeps blanks. A listing nation filter in the screen drops deals with a blank nation, even with `IncludeNull=True`, so "United States or blank" is a `keep` rule. |
| `items` | Item **codes**, never names, and without parameters. Step 3 adds the parameters (`Concat=";"` for items with several values, `Curn=USD` for amounts) and adds `TR.NISdcDealNumber` if it is missing. |
| `deals` | Instead of `date_item`, `date_from`, `date_to`: a list of SDC deal numbers to ask for, for example the deals of a table already built. `file` (a parquet file), `column` (the deal number column), `order_by` (columns that order the deals before the split), `max_chars` (longest screen, 70000). Step 5 then asks the deals by deal number (below). |

**Asking for a list of deals** (to add items to a table already built): the example is `requests\ipo_table_extra.json`, the 16,536 deals of the IPO table with 35 more items:

```json
{"name": "ipo_table_extra",
 "universe": "equity new issues",
 "deals": {"file": "D:\\WorkDatasets\\ipo_table\\sdc_ipo_step4_20261202.parquet", "column": "deal_no",
           "order_by": ["sdc_ipo_date", "deal_no"], "max_chars": 70000},
 "filters": [],
 "keep": {},
 "items": ["TR.NISdcDealNumber", "TR.NIOfferingTechnique", "..."]}
```

Items are listed by code because names are not unique: 41 names point to two or more codes, for example "Amended High File Price" is both `TR.NIAmendedHighFilePrice` and `TR.NIAmendedHighFilePriceUsd`.

**Where to find the codes:** the item table `sdc_ni_items_<date>.parquet` (equity new issues) has each item's name, code (`syntax`), description, tab, whether it can be a filter (`is_screenable`), whether it can be a column (`f_report_item`), and the unit the browser shows it in (`v_unit`, `scale_browser`). Its parameters are in `sdc_ni_item_params_<date>.parquet`. Both are in `catalog\` (made 2026-11-13).

**If there is no item table (or it is old):** the item lists come from the SDC app inside Workspace, which keeps a copy of them on the computer. They are LSEG's, so they are not shipped with this skill: each user makes them on their own computer, in two scripts. Neither sends anything to LSEG.

1. **Get the item lists, from the desktop app (the usual way):**
   1. In the Workspace desktop app (signed in), open SDC and wait until it has loaded. Nothing else is needed: when SDC opens it asks LSEG whether the item lists changed since the copy it keeps, and fetches them again if they did. Workspace can then be closed.
   2. Run `catalog\read_app_catalog.py`. It finds the lists the app keeps (`%APPDATA%\Refinitiv\Refinitiv Workspace\Cache\electron\IndexedDB\...indexeddb.blob\`), prints all of them (13 SDC lists on this computer, with the date each was stored and the SDC version), and saves equity new issues (`DEALSEQ`) and M&A (`DEALSMNA`) in the settings folder as `catalog\raw\sdc_dealseq_catalog_<date>.json` and `sdc_dealsmna_catalog_<date>.json`, where `<date>` is the day the app stored them.
   3. If it prints "not stored by the app", SDC has not been opened in the desktop app on this computer yet: do step 1.1 and run it again.
2. **Or from Workspace on the web (the old way, same files):** open SDC in Workspace on the web and open one equity session and one M&A session. Run `catalog\save_sdc_catalog.js` in the browser console of the Workspace tab. It saves `sdc_dealseq_catalog.json` and `sdc_dealsmna_catalog.json` to the browser's download folder: move them to `catalog\raw\` in the settings folder (`~/.lseg-sdc\catalog\raw\`) and add the date to their names (`sdc_dealseq_catalog_20261113.json`).
3. **Make the item tables:** set `v_outputfile` (the date in the JSON names) in `catalog\sdc_catalog_items.py` and run it. It writes the item and parameter tables for both lists to `catalog\` in the settings folder. Check: equity has 1,544 report items (the "All Items" count in SDC, 2026-12).

Both ways give the same tables: built from the desktop app's lists of 2026-12-02, equity is identical to the web tables of 2026-11-13 in every cell (1,587 items, 4,454 parameter rows); M&A has one item fewer (LSEG removed `TR.MnAUpdateStamp` in between).

## Step 3: turn the request file into the fields to request
Set `v_request` (the request file name, without `.json`), `v_catalog` (date of the item tables) and `v_outputfile` (today) in the config cell of `scripts\step3_item_lookup.py`, then run it from the copied `scripts` folder. It runs on this computer only and sends nothing to LSEG.

What it does:
1. Reads the request file and the equity new issues item tables in `catalog\` of the settings folder.
2. Puts `TR.NISdcDealNumber` first (added if missing): it is the key that joins downloads.
3. Checks the codes: every item must be a report item (`f_report_item = 1`); the date item (or `TR.NISdcDealNumber` for a request with `deals`) and every filter code must be screenable. If not, it prints the codes and stops: fix them in the request file and run again.
4. Adds each item's parameters the way the SDC browser sets them:
   - `Concat=";"` on items that take it: one row per deal, several values joined by `;`.
   - `Curn=USD` on items that take it.
   - `Scale` from the unit the browser shows the item in (`scale_browser` in the item table): millions -> `Scale=6`, thousands -> `Scale=3`, units -> `Scale=0`.
   - `IsPrimaryTranche` is not added: its default is what the browser uses.
5. Saves the field list to `<data folder>\<request name>\items_<date>.parquet` (one row per item: code, name, description, tab, data type, unit, parameters, `field` = what is sent to LSEG) and prints it.

Example, `example_ipo_jan2020`: `TR.NISdcDealNumber`, `TR.NIOfferPrice(Curn=USD)`, `TR.NILeadManagersCode(Concat=";")`.

## Step 4 (optional): test one day
Only when the user wants it. It sends **1 request** to LSEG, so step 1 must say OK and the user must say yes.

Set `v_request`, `v_items` (date of the step 3 item list) and `v_test_day` in the config cell of `scripts\step4_test_day.py` and run it from the copied `scripts` folder.

What it does:
1. Builds the screen from the request file for the test day: `SCREEN(U(IN(DEALS)),BETWEEN(<date item>,<day>,<day>),<filters>)`. `U(IN(DEALS))` is all new issues, bonds included; the browser's content set ("Global New Issues > Common Stock") is the filter `IN(TR.NISubContentSet,"EQ_CS")` in the request file.
2. Opens the Workspace session, sends the one request with the step 3 fields, and always closes the session.
3. Renames the columns from the display names LSEG returns to `TR_` + code (for example `TR_NIIssueDate`), the names of the SDC browser export. The columns come back in the order asked, after `Instrument`; it stops if the count differs.
4. Drops rows with no deal number and prints how many (should be 0 with `Concat`), the distinct deals, and for each column how many values are filled, its type and an example.
5. Saves `<data folder>\<request name>\test_<day>.parquet`.

The script works with httpx 0.28: lseg-data 2.1.1 passes its proxy list to httpx as a dict, which httpx 0.28 rejects (`'dict' object has no attribute 'url'`), so the script gives the library httpx clients built the 0.28 way. The library is not changed.

Joined values (items with `Concat`) can come back in a different order from one request to the next. Compare them as sets.

## Step 5: the download
It sends requests to LSEG: step 1 must say OK, and before running say how many requests it will send and get the user's yes.

Set `v_request`, `v_items` (date of the step 3 item list) and `v_window` in the config cell of `scripts\step5_download.py` and run it from the copied `scripts` folder. `v_window = None` asks the whole date range in one request; `'YS'`, `'QS'`, `'MS'` ask one year, quarter or month per request. Keep each request under about 120,000 rows (the user's limit). The full IPO history (`ipo_mandatory`) is 88,833 rows, so it is one request (182 seconds).

What it does:
1. Splits the date range into windows and skips the windows already covered by saved files, so a stopped run continues where it stopped.
2. Sends one request per window, one at a time (never in parallel), with the session always closed at the end. It prints the number of requests before sending any.
3. **Retry:** LSEG sometimes answers without running the screen: error 801 "EQUITY(public, active, primary) processing failed", or an empty table. The same request works when asked again (the year 2000 failed in 1.0 second and gave 4,472 rows an hour later). So a failed or empty answer is asked again, same window, after 5 and then 30 seconds, up to 3 tries. Splitting the window does not help: the window size is not the cause.
4. After 3 tries: an empty table is saved as 0 deals with a note in the log (it may be a window with no deals); an error is logged and the window stays unsaved, to be asked again on the next run.
5. Renames the columns to `TR_` + code, drops rows with no deal number (0 expected), and saves each window as `parts\<from>_<to>.parquet`.
6. Adds one row per try to `download_log.parquet` (window, try, rows, deals, seconds, error, note) and prints the days still not saved.

**A request with `deals`** (a list of deal numbers instead of a date range): `v_window` is not used. The windows are groups of deals:
1. Reads the deal numbers from the request's `file` and `column`, in the `order_by` order; stops if a deal number repeats.
2. Each group is one screen `SCREEN(U(IN(DEALS)),IN(TR.NISdcDealNumber,"65262002","65264002",...),<filters>)`. The deals are split evenly by characters into the fewest screens of at most `max_chars` characters. Each deal adds its number, two quotes and a comma.
3. Why `max_chars` is 70,000: Workspace on this computer refuses a longer request itself (error 413 "request entity too large", from `eikon-api-proxy-core` in the Workspace install folder; the request does not reach LSEG). Refused: 199,255 characters (16,536 deals) and 93,696 (8,268). Worked: 42,619 (4,000) and 71,699 (5,512) (2026-12-02).
4. A list of instrument ids (the `instrument` column of a download) does not work as the universe: "Unable to resolve all requested identifiers". The same deals asked through the deal number screen come back with those ids.
5. Saves each group as `parts\deals_01_of_03.parquet` and so on, and the window of each deal in `deal_windows.parquet`. A later run with another deal list or split stops instead of mixing with saved parts. At the end it prints the windows not saved and the asked deals that did not come back.

Example, `ipo_table_extra`: 16,536 deals, 199,256 characters -> 3 screens of about 66,450 characters (6,000, 5,428 and 5,108 deals), 3 requests, 71 seconds.

## Step 6: combine, keep rule, clean
Set `v_request` and `v_outputfile` in `scripts\step6_combine.py` and run it. It runs on this computer only.

What it does:
1. Combines the part files and checks that no deal number repeats (prints the count, 0 expected).
2. Applies the request's `keep` rule, for example listing nation United States or blank.
3. Cleans what the API writes differently from the SDC browser:
   - a missing ticker comes as `N/A` or `NA`: set to empty;
   - a date read with the wrong century (filing date 2071 instead of 1971): a date more than 50 years after the issue date is moved back 100 years (only when the download has the issue date).
4. Saves `<data folder>\<request name>\sdc_<request name>_<date>.parquet`, one row per deal, `TR_` column names as in the SDC browser export.
