# %%
#step 4 (optional): request one day with all the fields, to see rows, blanks, columns and units before the full download
#sends 1 request to LSEG: Workspace must be open and signed in (step 1)
import sys
import json
import httpx
import pandas as pd
import lseg.data as ld
from lseg.data._core.session import http_service
from pathlib import Path

# %%
#lseg-data 2.1.1 passes its proxy list to httpx as a dict ({} when there is no proxy); httpx 0.28 accepts only one proxy or none
#and fails with "'dict' object has no attribute 'url'" (2026-12-02 yk). give the library clients built the httpx 0.28 way:
#no proxy -> none; a proxy list -> one transport per scheme (mounts)
http_service.get_httpx_client = lambda proxies, **kwargs: httpx.Client(mounts={k: (httpx.HTTPTransport(proxy=v) if v else None) for k, v in (proxies or {}).items()} or None, **kwargs)
http_service.get_httpx_client_async = lambda proxies, **kwargs: httpx.AsyncClient(mounts={k: (httpx.AsyncHTTPTransport(proxy=v) if v else None) for k, v in (proxies or {}).items()} or None, **kwargs)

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
v_request = 'ipo_mandatory'
v_items = '20261202'
v_test_day = '2020-12-10'

# %%
#load the request and the field list made by step 3, and build the screen for the test day
d_request = json.load(open(lseg_settings.request_file(v_request), encoding='utf-8-sig'))
p_out = p_data / d_request['name']
df_items1 = pd.read_parquet(f"{p_out}/items_{v_items}.parquet")
l_fields = df_items1['field'].tolist()
#U(IN(DEALS)) = equity new issues deals; BETWEEN on the date item for one day; then the request's filters
v_screen = f"SCREEN(U(IN(DEALS)),BETWEEN({d_request['date_item']},{v_test_day},{v_test_day})," + ','.join(d_request['filters']) + ')'
print(v_screen)
print(len(l_fields), 'fields')

# %%
#the one request: open the workspace session, get the data, always close the session
ld.open_session('desktop.workspace')
try:
    df_raw1 = ld.get_data(v_screen, l_fields)
finally:
    ld.close_session()
print('rows and columns returned:', df_raw1.shape)

# %%
#columns come back as display names in the order asked, after 'Instrument': rename them to TR_ codes as in the sdc browser export
assert df_raw1.shape[1] == len(l_fields) + 1, 'column count differs from the field list'
df_test1 = df_raw1.copy()
df_test1.columns = ['instrument'] + ['TR_' + c[3:] for c in df_items1['syntax']]
#rows with no deal number are extra rows the api adds for items with several values (should be 0 with Concat)
s_blank = df_test1['TR_NISdcDealNumber'].isna() | (df_test1['TR_NISdcDealNumber'].astype(str).str.strip() == '')
df_test2 = df_test1[~s_blank].copy()
print(f"in: {df_test1.shape} | rows with no deal number: {int(s_blank.sum())} | out: {df_test2.shape} | distinct deals: {df_test2['TR_NISdcDealNumber'].nunique()}")

# %%
#diagnostics: filled values and type per column
print(pd.DataFrame({'filled': df_test2.notna().sum(), 'type': df_test2.dtypes.astype(str), 'example': df_test2.iloc[0] if len(df_test2) else None}).to_string())

# %%
df_test2.to_parquet(f"{p_out}/test_{v_test_day}.parquet", index=False)
print('saved', f"{p_out}/test_{v_test_day}.parquet", df_test2.shape)
