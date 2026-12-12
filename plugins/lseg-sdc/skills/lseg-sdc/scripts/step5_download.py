# %%
#step 5: full download, one request per window (a date window, or a group of deals from a deal list), each window saved to its own file,
#every request logged
#sends one request per window to LSEG, one at a time (no parallel requests to an outside site)
#before running: say how many requests it will send and get the user's yes; step 1 must say OK
import sys
import json
import math
import time
from datetime import datetime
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
#request and settings: change accordingly
v_request = 'ipo_table_extra'
v_items = '20261202'
#date range requests only. window length: None one window for the whole date range, 'YS' a year, 'QS' a quarter, 'MS' a month
#(keep each window under about 120,000 rows: user's limit, 2026-12-02)
v_window = None
#seconds to wait between requests (a polite pace chosen by us, not an LSEG rule)
v_pause = 1.0
#tries per window and the seconds to wait before each new try: the server sometimes answers without running the screen
#(error 801 "processing failed" or an empty table); the same request worked when asked again (year 2000, 2026-12-02 yk)
v_tries = 3
l_wait = [5, 30]
#False: windows already saved are skipped (a stopped run continues where it stopped); True: request them again
v_refresh = False

# %%
#the request and the step 3 field list
d_request = json.load(open(lseg_settings.request_file(v_request), encoding='utf-8-sig'))
p_out = p_data / d_request['name']
p_parts = p_out / 'parts'
p_parts.mkdir(parents=True, exist_ok=True)
df_items1 = pd.read_parquet(f"{p_out}/items_{v_items}.parquet")
l_fields = df_items1['field'].tolist()
l_columns = ['instrument'] + ['TR_' + c[3:] for c in df_items1['syntax']]
v_filters = ''.join(',' + f for f in d_request['filters'])

# %%
#windows of a date range request: one screen per date window, file <from>_<to>; a window is saved when the part files cover every one of its days
def date_windows():
    v_from, v_to = pd.Timestamp(d_request['date_from']), pd.Timestamp(d_request['date_to'])
    l_starts = [v_from] if v_window is None else sorted(set([v_from] + list(pd.date_range(v_from, v_to, freq=v_window))))
    l_ends = [s - pd.Timedelta(days=1) for s in l_starts[1:]] + [v_to]
    df_win1 = pd.DataFrame({'window_from': l_starts, 'window_to': l_ends})
    df_win1['window'] = [f"{a:%Y%m%d}_{b:%Y%m%d}" for a, b in zip(df_win1['window_from'], df_win1['window_to'])]
    df_win1['screen'] = [f"SCREEN(U(IN(DEALS)),BETWEEN({d_request['date_item']},{a:%Y-%m-%d},{b:%Y-%m-%d}){v_filters})" for a, b in zip(df_win1['window_from'], df_win1['window_to'])]
    s_covered = set()
    for p in p_parts.glob('*.parquet'):
        a, b = [pd.Timestamp(x) for x in p.stem.split('_')]
        s_covered.update(pd.date_range(a, b))
    df_win1['f_saved'] = [int(all(d in s_covered for d in pd.date_range(a, b))) for a, b in zip(df_win1['window_from'], df_win1['window_to'])]
    return df_win1

#windows of a deal list request: the deal numbers in the request's order, split evenly by characters into the fewest screens of at most
#max_chars characters each. a screen of 93,696 characters (8,268 deals) was refused by workspace itself (error 413 "request entity too large"),
#5,512 deals in 71,699 characters worked (2026-12-02 yk). each deal adds its number, two quotes and a comma to the screen.
#example: the ipo table, 16,536 deals, 199,256 characters -> 3 screens of about 66,450 characters (6,000, 5,428 and 5,108 deals)
def deal_windows():
    d_deals = d_request['deals']
    df_deals1 = pd.read_parquet(d_deals['file']).sort_values(d_deals.get('order_by', [d_deals['column']]))
    l_deal = df_deals1[d_deals['column']].astype('int64').astype(str).tolist()
    assert len(set(l_deal)) == len(l_deal), 'the deal list has repeated deal numbers'
    v_screen_of = lambda l: "SCREEN(U(IN(DEALS)),IN(TR.NISdcDealNumber," + ','.join(f'"{d}"' for d in l) + f"){v_filters})"
    s_chars = pd.Series([len(d) + 3 for d in l_deal]).cumsum()
    n_windows = math.ceil(len(v_screen_of(l_deal)) / d_deals['max_chars'])
    #more windows if an even split still leaves a screen over the limit
    while True:
        s_window = ((s_chars - 1) // (s_chars.iloc[-1] / n_windows)).astype(int).clip(upper=n_windows - 1) + 1
        l_groups = [[d for d, w in zip(l_deal, s_window) if w == k] for k in range(1, n_windows + 1)]
        if max(len(v_screen_of(g)) for g in l_groups) <= d_deals['max_chars']:
            break
        n_windows += 1
    df_win1 = pd.DataFrame({'window': [f"deals_{k:02d}_of_{n_windows:02d}" for k in range(1, n_windows + 1)], 'deals_asked': [len(g) for g in l_groups],
                            'first_deal': [g[0] for g in l_groups], 'last_deal': [g[-1] for g in l_groups], 'screen': [v_screen_of(g) for g in l_groups]})
    df_win1['screen_chars'] = df_win1['screen'].str.len()
    #the window of each deal is saved: a later run with a different deal list or split must not mix with saved parts
    df_map1 = pd.DataFrame({'deal_no': l_deal, 'window': [df_win1['window'].iloc[w - 1] for w in s_window]})
    p_map = p_out / 'deal_windows.parquet'
    if p_map.exists() and any(p_parts.glob('*.parquet')):
        assert pd.read_parquet(p_map).equals(df_map1), 'the deal list or its split differs from the saved parts: move the parts folder away or use the same list'
    df_map1.to_parquet(p_map, index=False)
    df_win1['f_saved'] = [int((p_parts / f"{w}.parquet").exists()) for w in df_win1['window']]
    return df_win1

df_windows1 = deal_windows() if 'deals' in d_request else date_windows()
df_windows2 = df_windows1 if v_refresh else df_windows1[df_windows1['f_saved'] == 0]
print(df_windows1.drop(columns='screen').to_string(index=False))
print(f"{d_request['name']}: {len(l_fields)} fields | windows: {len(df_windows1)} | already saved: {int(df_windows1['f_saved'].sum())} | requests to send: {len(df_windows2)} (up to {v_tries} tries each)")

# %%
#the requests, one window at a time. a try that comes back as an error or as an empty table is asked again, same window, after a wait.
#after v_tries: an empty table is saved as 0 deals with a note (it may be a window with no deals); an error is logged and the window
#stays unsaved (asked again on the next run)
l_log = []
if len(df_windows2):
    ld.open_session('desktop.workspace')
    try:
        for row in df_windows2.itertuples():
            v_part_file = f"{p_parts}/{row.window}.parquet"
            for v_try in range(1, v_tries + 1):
                v_start = time.time()
                v_error, v_note, n_rows, n_blank, n_deals = None, None, 0, 0, 0
                try:
                    df_raw1 = ld.get_data(row.screen, l_fields)
                    if len(df_raw1) == 0 and v_try < v_tries:
                        raise ValueError('empty table')
                    if len(df_raw1) == 0:
                        df_part1 = pd.DataFrame(columns=l_columns)
                        v_note = f'empty table after {v_tries} tries: saved as 0 deals'
                    else:
                        assert df_raw1.shape[1] == len(l_columns), f'{df_raw1.shape[1]} columns returned, {len(l_columns)} expected'
                        df_part1 = df_raw1.copy()
                        df_part1.columns = l_columns
                    #rows with no deal number are extra rows the api adds for items with several values (0 expected with Concat)
                    s_blank = df_part1['TR_NISdcDealNumber'].isna() | (df_part1['TR_NISdcDealNumber'].astype(str).str.strip() == '')
                    df_part2 = df_part1[~s_blank].copy()
                    df_part2.to_parquet(v_part_file, index=False)
                    n_rows, n_blank, n_deals = len(df_part1), int(s_blank.sum()), df_part2['TR_NISdcDealNumber'].nunique()
                except Exception as e:
                    v_error = (type(e).__name__ + ': ' + str(e))[:500]
                l_log.append({'request': d_request['name'], 'window': row.window, 'window_from': getattr(row, 'window_from', pd.NaT), 'window_to': getattr(row, 'window_to', pd.NaT),
                              'deals_asked': getattr(row, 'deals_asked', None), 'try': v_try, 'rows': n_rows, 'rows_no_deal_number': n_blank,
                              'deals': n_deals, 'seconds': round(time.time() - v_start, 1), 'error': v_error, 'note': v_note, 'logged_at': datetime.now()})
                print(f"{row.window} | try {v_try} | rows {n_rows} | no deal number {n_blank} | deals {n_deals} | {l_log[-1]['seconds']} s" + (f" | ERROR {v_error[:120]}" if v_error else '') + (f" | {v_note}" if v_note else ''), flush=True)
                if v_error is None:
                    break
                if v_try < v_tries:
                    time.sleep(l_wait[min(v_try, len(l_wait)) - 1])
            time.sleep(v_pause)
    finally:
        ld.close_session()

# %%
#log: every request of every run is added to download_log.parquet in the download's folder
df_log1 = pd.DataFrame(l_log)
p_log = p_out / 'download_log.parquet'
if len(df_log1):
    df_log2 = pd.concat([pd.read_parquet(p_log), df_log1], ignore_index=True) if p_log.exists() else df_log1
    df_log2.to_parquet(p_log, index=False)
    print(f"this run: {len(df_log1)} requests | errors: {int(df_log1['error'].notna().sum())} | rows: {int(df_log1['rows'].sum())} | seconds: {df_log1['seconds'].sum():.0f} | log: {p_log} ({len(df_log2)} rows)")

# %%
#what is still missing: date range -> days not covered by a part file; deal list -> windows not saved, and asked deals that did not come back
if 'deals' in d_request:
    df_windows3 = deal_windows()
    print('windows still not saved:', df_windows3.loc[df_windows3['f_saved'] == 0, 'window'].tolist(), '(run again to request them)' if (df_windows3['f_saved'] == 0).any() else '')
    l_parts = [p_parts / f"{w}.parquet" for w in df_windows3.loc[df_windows3['f_saved'] == 1, 'window']]
    s_got = set(pd.concat([pd.read_parquet(p, columns=['TR_NISdcDealNumber']) for p in l_parts])['TR_NISdcDealNumber'].astype(str)) if l_parts else set()
    df_map2 = pd.read_parquet(p_out / 'deal_windows.parquet')
    s_asked = set(df_map2.loc[df_map2['window'].isin([p.stem for p in l_parts]), 'deal_no'])
    print(f"deals in saved windows: asked {len(s_asked)} | returned {len(s_got & s_asked)} | not returned {len(s_asked - s_got)} | returned but not asked {len(s_got - set(df_map2['deal_no']))}")
else:
    v_from, v_to = pd.Timestamp(d_request['date_from']), pd.Timestamp(d_request['date_to'])
    s_covered = set()
    for p in p_parts.glob('*.parquet'):
        a, b = [pd.Timestamp(x) for x in p.stem.split('_')]
        s_covered.update(pd.date_range(a, b))
    l_missing = [d for d in pd.date_range(v_from, v_to) if d not in s_covered]
    print('days still not saved:', len(l_missing), [f'{d:%Y-%m-%d}' for d in l_missing][:20], '(run again to request them)' if l_missing else '')
