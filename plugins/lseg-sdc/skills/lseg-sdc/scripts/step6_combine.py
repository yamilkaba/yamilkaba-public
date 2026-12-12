# %%
#step 6: combine the downloaded windows into one table, apply the request's keep rule and clean the values the api writes differently
#runs on this computer only: reads the part files of step 5, sends nothing to LSEG
import sys
import json
import pandas as pd
from pathlib import Path

# %%
#folders, kept outside the skill folder so an update of the skill does not remove them (lseg_settings.py, in the scripts folder): the download folder from
#config.json in ~/.lseg-sdc, the item tables in its catalog folder, the request files in its requests folder (else the examples in the skill's requests folder)
p_skill = Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its scripts folder
sys.path.append(str(p_skill / 'scripts'))
import lseg_settings
p_data = lseg_settings.data_root()
p_catalog = lseg_settings.p_catalog

# %%
#request and dates: change accordingly
v_request = 'ipo_table_extra'
v_outputfile = '20261202'

# %%
#load the request and every part file of the download
d_request = json.load(open(lseg_settings.request_file(v_request), encoding='utf-8-sig'))
p_out = p_data / d_request['name']
l_parts = sorted((p_out / 'parts').glob('*.parquet'))
df_sdc1 = pd.concat([pd.read_parquet(p) for p in l_parts], ignore_index=True)
print(f"{len(l_parts)} part files | rows: {len(df_sdc1)} | distinct deals: {df_sdc1['TR_NISdcDealNumber'].nunique()}")

# %%
#one row per deal: windows do not overlap, so a deal number on two rows would be a download problem - should print 0
df_dups_deal = df_sdc1[df_sdc1['TR_NISdcDealNumber'].duplicated(keep=False)]
print('rows with a repeated deal number:', len(df_dups_deal))
df_sdc2 = df_sdc1.drop_duplicates('TR_NISdcDealNumber').drop(columns='instrument').copy()

# %%
#keep rule of the request: a column keeps the listed values; "" keeps blanks
#(ipo_mandatory: listing nation United States or blank; blank nation deals such as TEL Electronics 1040002 are in the browser export too)
df_sdc3 = df_sdc2.copy()
for v_code, l_values in d_request.get('keep', {}).items():
    v_col = 'TR_' + v_code[3:]
    s_keep = df_sdc3[v_col].isin([v for v in l_values if v != ''])
    if '' in l_values:
        s_keep = s_keep | df_sdc3[v_col].isna() | (df_sdc3[v_col].astype(str).str.strip() == '')
    print(f"keep {v_col} in {l_values}: in {len(df_sdc3)} | out {int(s_keep.sum())}")
    df_sdc3 = df_sdc3[s_keep].copy()

# %%
#values the api writes differently from the sdc browser (checked against the browser export of 2026-11-04 on 21,198 deals, 2026-12-02 yk):
#a missing ticker comes as 'N/A' (431 deals) or 'NA' (117 deals) where the browser has an empty cell -> empty
#a filing date read with the wrong century (Intel 63890002 and Southwest Airlines 64307002: 2071 instead of 1971) -> 100 years earlier
#when it is more than 50 years after the issue date
df_sdc4 = df_sdc3.copy()
if 'TR_NIIssuerPrimayTickerSymbol' in df_sdc4:
    s_na = df_sdc4['TR_NIIssuerPrimayTickerSymbol'].isin(['N/A', 'NA'])
    df_sdc4.loc[s_na, 'TR_NIIssuerPrimayTickerSymbol'] = pd.NA
    print('tickers N/A or NA set to empty:', int(s_na.sum()))
#(only when the download has the issue date)
for v_col in [c for c in df_sdc4.columns if 'TR_NIIssueDate' in df_sdc4 and c != 'TR_NIIssueDate' and pd.api.types.is_datetime64_any_dtype(df_sdc4[c])]:
    s_century = df_sdc4[v_col] > df_sdc4['TR_NIIssueDate'] + pd.DateOffset(years=50)
    df_sdc4.loc[s_century, v_col] = df_sdc4.loc[s_century, v_col] - pd.DateOffset(years=100)
    print(f"{v_col}: dates moved back 100 years: {int(s_century.sum())}")

# %%
df_sdc4.to_parquet(f"{p_out}/sdc_{d_request['name']}_{v_outputfile}.parquet", index=False)
print('saved', f"{p_out}/sdc_{d_request['name']}_{v_outputfile}.parquet", df_sdc4.shape)
