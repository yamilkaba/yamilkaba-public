# yamilkaba-public

A Claude Code plugin marketplace.

| Plugin | What it does |
|---|---|
| `ipo-table` | Builds an IPO table that links SDC deals to CRSP permnos, Jay Ritter's IPO file and values read from SEC prospectuses. Needs your own SDC and CRSP downloads. |
| `lseg-sdc` | Downloads SDC data (new issues, IPOs, M&A) from LSEG Workspace with your own account, as one clean parquet table per download. Needs the Workspace desktop app on Windows. |
| `wrds-download` | Downloads WRDS tables (CRSP, Compustat, any schema) as parquet with your own account, in parallel within your connection limit, or uses the WRDS data you already have. |

## Install

In Claude Code:

```
/plugin marketplace add yamilkaba/yamilkaba-public
/plugin install <plugin>@yamilkaba-public
```

Start a new session after installing; a plugin's skills do not load until then.

## Updates

```
/plugin marketplace update yamilkaba-public
```

To get updates on their own: `/plugin`, Marketplaces tab, turn auto-update on for yamilkaba-public (it is off by default). The new version loads at your next launch.

Each plugin's README lists its changes.
