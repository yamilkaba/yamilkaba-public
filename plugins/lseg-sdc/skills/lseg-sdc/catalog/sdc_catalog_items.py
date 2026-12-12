# %%
import sys
import json
import pandas as pd
from pathlib import Path

# %%
#catalog folder, in the settings folder ~/.lseg-sdc and not in the skill folder: the item lists are LSEG's, made on each computer, and an update of the skill replaces its folder
#(lseg_settings.py in the scripts folder). the tables go here, the json lists in its raw folder
p_skill = Path(__file__).resolve().parent.parent if '__file__' in globals() else Path.cwd().parent #the skill folder: this program is in its catalog folder
sys.path.append(str(p_skill / 'scripts'))
import lseg_settings
p_path = lseg_settings.p_catalog
p_path.mkdir(parents=True, exist_ok=True)
v_outputfile='20261113'
#json file tag -> output table tag
d_files = {'dealseq': 'ni', 'dealsmna': 'mna'}

# %%
#walk the category tree and keep one row per item and category it sits under
d_rows_items = {}
d_rows_params = {}
for v_file, v_tag in d_files.items():
    d_json = json.load(open(f"{p_path}/raw/sdc_{v_file}_catalog_{v_outputfile}.json", encoding='utf-8-sig'))
    l_items = []
    l_stack = [(c, []) for c in d_json['record']['data']['data']['categories']]
    while l_stack:
        d_cat, l_catpath = l_stack.pop()
        l_catpath2 = l_catpath + [d_cat['name']]
        for d_item in d_cat.get('items') or []:
            l_items.append((d_item, l_catpath2))
        for d_child in d_cat.get('childCategories') or []:
            l_stack.append((d_child, l_catpath2))
    d_rows_items[v_tag] = l_items
    print(v_tag, 'item rows (item x category):', len(l_items))

# %%
#items table: one row per item, categories joined when an item sits under more than one
d_df_items = {}
for v_tag, l_items in d_rows_items.items():
    l_rows = []
    for d_item, l_catpath in l_items:
        l_outcols = [c['id'] for c in ((d_item.get('outputColumns') or {}).get('columns') or [])]
        l_rows.append({
            'item_id': d_item['id'],
            'name': d_item['name'],
            'syntax': d_item['path'],
            'description': d_item.get('description'),
            'tab': l_catpath[2] if len(l_catpath) > 2 else None,
            'subtab': ' > '.join(l_catpath[3:]) if len(l_catpath) > 3 else None,
            'category_path': ' > '.join(l_catpath),
            'cat_id': d_item.get('catId'),
            'data_type': d_item.get('dataType'),
            'sdc_code': ';'.join(d_item.get('sdcCode') or []) or None,
            'f_code_output': int('code' in l_outcols),
            'output_columns': l_outcols,
            'pick_list_type': d_item.get('pickListType'),
            'universe_types': d_item.get('universeTypes') or [],
            'is_screenable': d_item.get('isScreenable'),
            'f_report_item': int(bool(d_item.get('isGrid'))),
            #unit the sdc browser shows the item in: M millions, T thousands, U units (N: not a number)
            'v_unit': d_item.get('vUnit'),
            #Scale the browser uses for the item, from its unit; only for items that take a Scale parameter
            #(matches the sdc app on the 6 workshop items with a Scale: M -> 6, U -> 0, 2026-12-02 yk)
            'scale_browser': {'M': 6, 'T': 3, 'U': 0}.get(d_item.get('vUnit')) if any(p.get('id') == 'Scale' for p in ((d_item.get('parameterSet') or {}).get('parameters') or [])) else None,
        })
    df_items1 = pd.DataFrame(l_rows)
    #an item listed under several categories gets one row, with all its category paths
    df_items2 = df_items1.groupby('item_id', as_index=False, sort=False).agg(
        **{c: (c, 'first') for c in df_items1.columns if c not in ('item_id', 'category_path')},
        category_path=('category_path', lambda s: ' ; '.join(dict.fromkeys(s))),
        n_categories=('category_path', 'nunique'))
    print(f"{v_tag} in: {df_items1.shape} | out: {df_items2.shape}")
    d_df_items[v_tag] = df_items2

# %%
#parameters table: one row per item and parameter, as stored in the catalogue
d_df_params = {}
for v_tag, l_items in d_rows_items.items():
    l_rows = []
    l_seen = set()
    for d_item, l_catpath in l_items:
        if d_item['id'] in l_seen:
            continue
        l_seen.add(d_item['id'])
        for v_order, d_p in enumerate((d_item.get('parameterSet') or {}).get('parameters') or []):
            l_values = d_p.get('values') or []
            l_rows.append({
                'item_id': d_item['id'],
                'syntax': d_item['path'],
                'param_order': v_order + 1,
                'param_id': d_p.get('id'),
                'param_name': d_p.get('name'),
                'param_description': d_p.get('description'),
                'param_type': (d_p.get('dataType') or {}).get('typeName'),
                'default_cache': d_p.get('default'),
                'choice_ids': [str(x.get('id')) for x in l_values],
                'choice_names': [str(x.get('name')) for x in l_values],
                'is_multi': d_p.get('isMultiSelection'),
                'is_required': d_p.get('isRequired'),
                'lookup': json.dumps(d_p['lookup']) if d_p.get('lookup') else None,
                'f_screening_only': int(d_p.get('sr') == 's'),
                'param_set_id': (d_item.get('parameterSet') or {}).get('pSetId'),
            })
    df_params1 = pd.DataFrame(l_rows)
    print(v_tag, 'parameter rows:', len(df_params1), '| items with parameters:', df_params1['item_id'].nunique())
    d_df_params[v_tag] = df_params1

# %%
#diagnostics: report item counts (equity should be 1544, the All Items count in the app) and unique syntax
for v_tag, df in d_df_items.items():
    print(v_tag, 'items:', len(df), '| report items:', df['f_report_item'].sum(), '| unique syntax:', df['syntax'].nunique(), '| with code output:', df['f_code_output'].sum())
    print(df[df['f_report_item'] == 1].groupby(['tab'], dropna=False).size().to_string())

# %%
for v_tag in d_files.values():
    d_df_items[v_tag].to_parquet(f"{p_path}/sdc_{v_tag}_items_{v_outputfile}.parquet", index=False)
    d_df_params[v_tag].to_parquet(f"{p_path}/sdc_{v_tag}_item_params_{v_outputfile}.parquet", index=False)
    print('saved', v_tag)
