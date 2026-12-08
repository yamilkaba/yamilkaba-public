# %%
#extra sdc items for the ipo table: the step 4 table with 35 more sdc items, joined by sdc deal number
#the items come from the lseg download ipo_table_extra (lseg-sdc skill, request ipo_table_extra.json): the deals of the step 4 table asked by deal number,
#3 requests of about 66,450 characters each (2026-12-02/03)
#run from the code folder: python jupytext_py\Ex1_08_extra_sdc_items.py. runs on this computer only, sends nothing outside it
import pandas as pd
from pathlib import Path

# %%
#folders and files: change accordingly
p_data = Path(r'SET_ME: your folder for the IPO table data (inputs and outputs)') #inputs and outputs of the ipo table
v_outputfile = '20261202' #day of the sdc download
p_extra = Path(r'SET_ME: your extra SDC items download (lseg-sdc request ipo_table_extra)') #the extra sdc items, one row per deal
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
