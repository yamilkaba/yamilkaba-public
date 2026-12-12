# %%
#step 3: turn the request file into the exact list of fields to request from LSEG
#runs on this computer only: reads the request file and the item tables, sends nothing to LSEG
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
v_catalog = '20261113'
v_outputfile = '20261202'

# %%
#load the request and the equity new issues item tables (items and their parameters)
d_request = json.load(open(lseg_settings.request_file(v_request), encoding='utf-8-sig'))
df_items1 = pd.read_parquet(f"{p_catalog}/sdc_ni_items_{v_catalog}.parquet")
df_params1 = pd.read_parquet(f"{p_catalog}/sdc_ni_item_params_{v_catalog}.parquet")
#a request selects deals either by a date range (date_item, date_from, date_to) or by a list of deal numbers (deals)
v_select = f"deal list {d_request['deals']['file']}" if 'deals' in d_request else f"{d_request['date_from']} to {d_request['date_to']}"
print('request:', d_request['name'], '|', v_select, '|', len(d_request['items']), 'items |', len(d_request['filters']), 'filters')

# %%
#sdc deal number goes first in every download: it is the key that joins downloads (step 7)
l_items = ['TR.NISdcDealNumber'] + [c for c in dict.fromkeys(d_request['items']) if c != 'TR.NISdcDealNumber']
#filter codes: the TR. code inside each condition, e.g. IN(TR.NIPrimaryListingNation,"US") -> TR.NIPrimaryListingNation
#a deal list request screens on the deal number itself, a date range request on its date item
l_filter_codes = (['TR.NISdcDealNumber'] if 'deals' in d_request else [d_request['date_item']]) + [next(w for w in f.replace('(', ' ').replace(')', ' ').replace(',', ' ').replace('=', ' ').split() if w.startswith('TR.')) for f in d_request['filters']]

# %%
#check the codes against the item table: items must be report items, filter codes must be screenable
s_report = df_items1.set_index('syntax')['f_report_item']
s_screen = df_items1.set_index('syntax')['is_screenable']
l_bad_items = [c for c in l_items if s_report.get(c) != 1]
l_bad_filters = [c for c in l_filter_codes if s_screen.get(c) != True]
print('items not found or not a report item:', l_bad_items)
print('filter codes not found or not screenable:', l_bad_filters)
assert not l_bad_items and not l_bad_filters, 'fix these codes in the request file and run again'

# %%
#parameters added to each item (checked 2026-12-02 yk on the 54 workshop items, which the sdc app set the same way):
#Concat=";" when the item takes it: one row per deal, several values joined by ; (without it the api adds extra rows with no deal number)
#Curn=USD when the item takes it: amounts and prices in us dollars
#Scale = the unit the sdc browser shows the item in (scale_browser in the item table: 6 millions, 3 thousands, 0 units)
#IsPrimaryTranche is left out: its default (False, as shown in the sdc item panel) gave the same values as the export (54 of 54 fields, 2026-11-11)
s_concat = set(df_params1.loc[df_params1['param_id'] == 'Concat', 'syntax'])
s_curn = set(df_params1.loc[df_params1['param_id'] == 'Curn', 'syntax'])
df_items2 = df_items1.set_index('syntax').loc[l_items, ['name', 'description', 'tab', 'data_type', 'v_unit', 'scale_browser']].reset_index()
df_items2['item_order'] = range(1, len(df_items2) + 1)
df_items2['params'] = [','.join((['Concat=";"'] if c in s_concat else []) + (['Curn=USD'] if c in s_curn else []) + ([f'Scale={int(s)}'] if pd.notna(s) else [])) for c, s in zip(df_items2['syntax'], df_items2['scale_browser'])]
df_items2['field'] = [c + (f'({p})' if p else '') for c, p in zip(df_items2['syntax'], df_items2['params'])]
print(df_items2[['item_order', 'syntax', 'name', 'field']].to_string(index=False))

# %%
#save the item list in the download's folder
p_out = p_data / d_request['name']
p_out.mkdir(parents=True, exist_ok=True)
df_items2.to_parquet(f"{p_out}/items_{v_outputfile}.parquet", index=False)
print('saved', f"{p_out}/items_{v_outputfile}.parquet", df_items2.shape)
