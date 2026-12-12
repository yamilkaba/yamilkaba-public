# SDC download skill (LSEG Workspace)

A Claude Code skill and Python programs to download SDC data (new issues, IPOs, M&A) from LSEG Workspace with your own LSEG account, one clean parquet table per download. `SKILL.md` holds the instructions Claude follows. This folder holds no SDC data and no LSEG item lists: you make the item lists on your own computer (step 1 of `SKILL.md`).

## What you need
- **An LSEG Workspace account with SDC**, and the Workspace **desktop app** installed, open and signed in. The web version alone does not work with `lseg-data`. Download: https://www.lseg.com/en/data-analytics/products/workspace/download-workspace
- **Windows.** The Workspace check (step 1) and the item list reader look in the Windows registry and in `%APPDATA%`. The Mac parts of the check are written but not tested.
- **Python** 3.14.8 with these packages. The programs were tested with the versions below; other versions may work:

  | package | version | used for |
  |---|---|---|
  | `lseg-data` | 2.1.1 | requests to LSEG Workspace |
  | `httpx` | 0.28.1 | used by `lseg-data` |
  | `pandas` | 3.0.6 | tables |
  | `pyarrow` | 26.0.0 | writing parquet |
  | `psutil` | 7.2.2 | checking that Workspace is running |

  `lseg-data` 2.1.1 fails with `httpx` 0.28 before sending anything (`'dict' object has no attribute 'url'`): it hands its proxy list to `httpx` in a form 0.28 no longer takes. The download scripts work around it by giving the library `httpx` clients built the 0.28 way; the library itself is not changed.
- **Claude Code**, to use it as a skill: install it as a plugin, or put this folder in your skills folder, e.g. `~/.claude/skills/lseg-sdc/`. The scripts also run on their own, from a terminal or as notebooks (Jupytext percent format).

## The scripts are templates
Copy `scripts/`, `catalog/` and `requests/` into your own project folder, keeping the three folders side by side, and run and edit them there: an update of the skill replaces its folder. The scripts find the example requests through the folder above them.

## Setup (once per computer)
Your settings, item tables, request files and downloads stay outside this skill's folder, because an update of the skill replaces the folder. Settings go in the settings folder `~/.lseg-sdc` (to use another folder, set the environment variable `LSEG_SDC_HOME` to it); downloads go to your own data folder.

1. Copy `config_example.json` to `config.json` in the settings folder and fill in `data_root`: the folder your downloads go to, any folder you choose (each request gets its own subfolder).
2. Make the item tables (step 1 of `SKILL.md`): open SDC in the Workspace desktop app, then run `catalog/read_app_catalog.py` and `catalog/sdc_catalog_items.py`. They go to `catalog/` in the settings folder. Nothing is sent to LSEG.
3. Your own request files go in `requests/` in the settings folder. The ones in the copied `requests/` are examples.

## Files
| file | what it is |
|---|---|
| `SKILL.md` | instructions for Claude: rules, the steps, how requests are sent |
| `config_example.json` | settings template, copied to `~/.lseg-sdc/config.json` |
| `requests/` | example request files: the items, filters and dates of a download. `ipo_table.json` and `ipo_table_extra.json` are the downloads of the IPO table project |
| `catalog/read_app_catalog.py` | reads the SDC item lists the desktop app keeps on your computer |
| `catalog/save_sdc_catalog.js` | the same lists from Workspace on the web (browser console) |
| `catalog/sdc_catalog_items.py` | turns the lists into the item and parameter tables |
| `scripts/lseg_settings.py` | finds your settings folder, item tables, request files and download folder (used by the other scripts) |
| `scripts/step1_check_workspace.py` | checks that Workspace is installed, open and signed in |
| `scripts/step3_item_lookup.py` | turns a request file into the fields to request |
| `scripts/step4_test_day.py` | one-day test of a request |
| `scripts/step5_download.py` | the download, in date windows or groups of deals |
| `scripts/step6_combine.py` | combines the parts into one clean table |

## Changes
- 0.1.2 (2026-12-11): the scripts are templates: copy scripts, catalog and requests into your own project and run them there (SKILL.md and README); the README says the versions were tested and others may work; config.json, request files and item lists are read with or without a byte-order mark (utf-8-sig)
- 0.1.1 (2026-12-10): the skill description names its author, Yamil Kaba
- 0.1.0 (2026-12-08): first version
