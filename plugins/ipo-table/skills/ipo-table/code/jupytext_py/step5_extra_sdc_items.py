# %%
#extra sdc items for the ipo table: the step 4 table with 35 more sdc items, joined by sdc deal number
#the items come from the lseg download ipo_table_extra (lseg-sdc skill, request ipo_table_extra.json): the deals of the step 4 table asked by deal number,
#3 requests of about 66,450 characters each (2026-12-02/03)
#run from the code folder: python jupytext_py\step5_extra_sdc_items.py. runs on this computer only, sends nothing outside it
import re
import zipfile
import pandas as pd
from pathlib import Path

# %%
#folders and files: change accordingly
p_data = Path(r'SET_ME: your folder for the IPO table data (inputs and outputs)') #inputs and outputs of the ipo table
v_outputfile = '20261202' #day of the sdc download
p_extra = Path(r'SET_ME: your extra SDC items download (lseg-sdc request ipo_table_extra)') #the extra sdc items, one row per deal
p_catalog = Path.home() / '.lseg-sdc' / 'catalog' / 'sdc_ni_items_20261113.parquet' #the lseg-sdc item table (made on your computer by the lseg-sdc skill), used only for the descriptions of the extra items in the dictionary. when it is missing the dictionary has their item codes only
v_csv = False #True = also a csv of the table and of its dictionary, both put in one zip (for people who do not use parquet); False = parquet only
#column names: sdc_ + the program column name of the workshop list (T03_EventStudy_SDC\guides\SDC data items needed by the program (mandatory and optional).csv);
#true/false flags start with f_sdc_
d_extra_cols = {'TR_NIOfferingTechnique': 'sdc_offering_technique', 'TR_NISharesOutstandingAfterOffer': 'sdc_shares_outstanding_after', 'TR_NISecurityTypeThisMkt': 'sdc_security_type',
                'TR_NINumTranchesInPackage': 'sdc_n_tranches', 'TR_NISDCTrancheId': 'sdc_tranche_id', 'TR_NIIsUnitIssue': 'f_sdc_unit_issue', 'TR_NIUnitSecurityType': 'sdc_unit_type',
                'TR_NIIsDepositaryIssue': 'f_sdc_depositary', 'TR_NIIsClosedEndFundOrTrustIssuer': 'f_sdc_closed_end', 'TR_NIIssuerREITType': 'sdc_reit_type',
                'TR_NISecurityTypeAllMkt': 'sdc_security_type_all', 'TR_NIFullHistorySecurityTypeCode': 'sdc_security_type_code', 'TR_NIProceedsAmtAllMkts': 'sdc_proceeds_all',
                'TR_NIOfferCurrency': 'sdc_offer_currency', 'TR_NIRelatedSDCDealNumber': 'sdc_related_sdc_deal_no', 'TR_NIRelatedDealNumber': 'sdc_related_deal_no',
                'TR_NIRelatedDealType': 'sdc_related_deal_type', 'TR_NIIssuerPublicStatus': 'sdc_public_status', 'TR_NIIssuerExchTicker': 'sdc_exchange',
                'TR_NIOrigLowFilePrice': 'sdc_file_price_low', 'TR_NIOrigHighFilePrice': 'sdc_file_price_high', 'TR_NIFullHistoryLowFilePrice': 'sdc_file_price_low_hist',
                'TR_NIFullHistoryHighFilePrice': 'sdc_file_price_high_hist', 'TR_NIGrossSpreadThisMktNonUsIssue': 'sdc_gross_spread', 'TR_NIGrossSpreadInclOverallotSoldAllMkts': 'sdc_gross_spread_global',
                'TR_NIGrossSpreadAsPctOfPrincipalAmtThisMktPrint': 'sdc_gross_spread_pct', 'TR_NILeadManagersCode': 'sdc_lead_managers', 'TR_NICoManagerCode': 'sdc_co_managers',
                'TR_NISecFileForm': 'sdc_sec_file_form', 'TR_NIIsVentureCapitalBackedIpo': 'f_sdc_vc_backed', 'TR_NIIssuerPrimarySic': 'sdc_sic_desc', 'TR_NIIssuerPrimaryHiTech': 'sdc_hightech_industry',
                'TR_NIIssuerBusDesc': 'sdc_business_desc', 'TR_NIIssuerState': 'sdc_state', 'TR_NIIssuerNation': 'sdc_nation'}

# %%
#the step 4 table and the extra items. the deal number is text in the download and a number in the ipo table: turned into a number before the join
df_step4 = pd.read_parquet(p_data / f"sdc_ipo_step4_{v_outputfile}.parquet")
df_extra1 = pd.read_parquet(p_extra)
assert set(df_extra1.columns) == {'TR_NISdcDealNumber'} | set(d_extra_cols), 'the download has other columns than the list above'
df_extra2 = df_extra1.rename(columns=d_extra_cols)
df_extra2['deal_no'] = df_extra2.pop('TR_NISdcDealNumber').astype('int64')
df_extra2 = df_extra2[['deal_no'] + list(d_extra_cols.values())]
print(f"step 4 deals {len(df_step4)} | extra item deals {len(df_extra2)} | repeated deal numbers: step 4 {df_step4['deal_no'].duplicated().sum()}, extra {df_extra2['deal_no'].duplicated().sum()}")

# %%
#the join: every step 4 deal keeps its row; should print 0 deals without extra items and 0 extra deals not in step 4
df_ipo1 = df_step4.merge(df_extra2, on='deal_no', how='left', validate='one_to_one', indicator=True)
print(f"in {len(df_step4)} | out {len(df_ipo1)} | step 4 deals without extra items {int((df_ipo1['_merge'] == 'left_only').sum())} | extra deals not in step 4 {int((~df_extra2['deal_no'].isin(df_step4['deal_no'])).sum())}")
df_ipo1 = df_ipo1.drop(columns='_merge')

# %%
#diagnostics: for each extra column, how many deals have a value (empty text does not count), its type and an example
d_filled = {c: df_ipo1[c].notna() & (df_ipo1[c].astype('string').str.strip() != '') for c in d_extra_cols.values()}
df_diag1 = pd.DataFrame({'filled': {c: int(s.sum()) for c, s in d_filled.items()}, 'type': df_ipo1[list(d_extra_cols.values())].dtypes.astype(str),
                         'example': {c: (df_ipo1.loc[s, c].iloc[0] if s.any() else None) for c, s in d_filled.items()}})
print(df_diag1.to_string())

# %%
df_ipo1.to_parquet(p_data / f"sdc_ipo_step4_extra_{v_outputfile}.parquet", index=False)
print('saved', p_data / f"sdc_ipo_step4_extra_{v_outputfile}.parquet", df_ipo1.shape)

# %%
#data dictionary of the table: the rows of the step 4 dictionary (step4_prospectus_table) and one row per extra item
#the description of an extra item is its sdc name and the first sentence of the lseg item text; the full text goes to lseg_definition
d_unit = {'sdc_proceeds_all': ' US dollars, millions.', 'sdc_gross_spread_global': ' US dollars, millions.', 'sdc_gross_spread': ' US dollars.', 'sdc_file_price_low': ' US dollars.', 'sdc_file_price_high': ' US dollars.',
          'sdc_file_price_low_hist': ' US dollars; several values joined by ;.', 'sdc_file_price_high_hist': ' US dollars; several values joined by ;.'} #units of the download (Scale and Curn parameters of the lseg-sdc request)
d_override = {'sdc_proceeds_all': 'Proceeds Amount All Markets: Total proceeds amount for the entire transaction (the lseg text says in Euros; the download asked Curn=USD).',
              'sdc_gross_spread_global': "Fees: Total Global Gross Spread: Total global manager's fee, shared among lead managers, co-managers and syndicate group."} #lseg text that is wrong for this download or garbled
s_concat = {'sdc_offering_technique', 'sdc_unit_type', 'sdc_security_type_code', 'sdc_related_sdc_deal_no', 'sdc_related_deal_no', 'sdc_related_deal_type', 'sdc_exchange', 'sdc_lead_managers', 'sdc_co_managers'} #items with several values per deal
df_cat1 = pd.read_parquet(p_catalog).drop_duplicates('syntax').set_index('syntax') if p_catalog.exists() else None
print('item table for the descriptions:', p_catalog if df_cat1 is not None else 'not found, item codes only')
l_rows = []
for v_tr, v_c in d_extra_cols.items():
    v_code = 'TR.' + v_tr[3:]
    v_desc, v_full = v_code + '.', ''
    if df_cat1 is not None and v_code in df_cat1.index:
        v_name, v_full = df_cat1.loc[v_code, 'name'], ' '.join(str(df_cat1.loc[v_code, 'description']).split())
        v_body = re.sub(r'^[^:]{0,80}:\s*', '', v_full) if ':' in v_full[:80] else v_full
        v_body = re.sub(r'^' + re.escape(v_name.split(': ')[-1]) + r':\s*', '', v_body) #the name written twice
        v_safe = v_body.replace('e.g.', 'e~g~').replace('i.e.', 'i~e~') #"e.g." and "i.e." do not end a sentence
        v_first = re.split(r'(?<=[a-z0-9\)])\.\s', v_safe, maxsplit=1)[0].rstrip('.').replace('e~g~', 'e.g.').replace('i~e~', 'i.e.') + '.'
        v_desc = d_override.get(v_c, f"{v_name}: {v_first}")
    l_rows.append({'variable': v_c, 'source': 'SDC (extra item)', 'sdc_item': v_code, 'description': v_desc + d_unit.get(v_c, '') + (' Several values joined by ;.' if v_c in s_concat else ''), 'lseg_definition': v_full})
df_dict1 = pd.concat([pd.read_parquet(p_data / f"sdc_ipo_step4_{v_outputfile}_dictionary.parquet").drop(columns=['column_order', 'type', 'deals_with_value']), pd.DataFrame(l_rows)], ignore_index=True)
df_dict1['lseg_definition'] = df_dict1['lseg_definition'].fillna('')
assert list(df_dict1['variable']) == list(df_ipo1.columns), f"dictionary and table columns differ: {set(df_dict1['variable']) ^ set(df_ipo1.columns)}"
df_dict1.insert(0, 'column_order', range(1, len(df_dict1) + 1))
df_dict1.insert(5, 'type', [str(df_ipo1[v_c].dtype) for v_c in df_dict1['variable']])
df_dict1.insert(6, 'deals_with_value', [int(d_filled[v_c].sum()) if v_c in d_filled else int((df_ipo1[v_c].notna() & (df_ipo1[v_c].astype('string').str.strip() != '')).sum()) for v_c in df_dict1['variable']])
df_dict1.to_parquet(p_data / f"sdc_ipo_step4_extra_{v_outputfile}_dictionary.parquet", index=False)
print(f"saved the dictionary: {len(df_dict1)} columns described")

# %%
#csv copies of the table and the dictionary, and both in one zip, for people who do not use parquet (v_csv). utf-8 with a byte order mark so that Excel reads the accents
if v_csv:
    p_zip = p_data / f"sdc_ipo_step4_extra_{v_outputfile}.zip"
    with zipfile.ZipFile(p_zip, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for df_x, v_name in [(df_ipo1, f"sdc_ipo_step4_extra_{v_outputfile}.csv"), (df_dict1, f"sdc_ipo_step4_extra_{v_outputfile}_dictionary.csv")]:
            df_x.to_csv(p_data / v_name, index=False, encoding='utf-8-sig')
            zf.write(p_data / v_name, arcname=v_name)
    print('saved the csv files and', p_zip)
