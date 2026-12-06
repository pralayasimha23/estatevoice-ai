import openpyxl, glob, os

base = r"D:\autoreport\autoreport\Media Plans\Projected Media Plans"
f_wgt = os.path.join(base, "2026-10 - Hyderabad Projects Monthly Media Plan - October 2026 Projected.xlsx")
f_dl_cand = glob.glob(os.path.join(base, "*October 2026 Projected (Deep Learning)*.xlsx"))
f_dl = sorted(f_dl_cand, key=os.path.getmtime)[-1]

wb_w = openpyxl.load_workbook(f_wgt, data_only=True)
wb_d = openpyxl.load_workbook(f_dl, data_only=True)

print("\n" + "="*85)
print(f"{'PROJECT':<12} | {'BUDGET (WEIGHTED)':<20} | {'BUDGET (DEEP LEARNING)':<22} | {'STATUS'}")
print("="*85)

for tab in ['OC33', 'TWOJ', 'GG', 'SIITA']:
    ws_w = wb_w[tab]
    ws_d = wb_d[tab]
    tot_row = 24 if tab=='OC33' else (34 if tab=='TWOJ' else (21 if tab=='GG' else 20))
    sp_w = ws_w.cell(tot_row, 11).value or 0
    sp_d = ws_d.cell(tot_row, 11).value or 0
    status = '100% CONSTANT MATCH' if sp_w == sp_d else 'DIFFERENT'
    print(f"{tab:<12} | Rs. {sp_w:>16,.0f} | Rs. {sp_d:>18,.0f} | {status}")

print("\n" + "="*85)
print("REMAINING PREDICTED METRICS (WITH IDENTICAL CONSTANT BUDGET)")
print("="*85)
for tab in ['OC33', 'TWOJ', 'GG', 'SIITA']:
    ws_w = wb_w[tab]
    ws_d = wb_d[tab]
    tot_row = 24 if tab=='OC33' else (34 if tab=='TWOJ' else (21 if tab=='GG' else 20))
    print(f"\n--- {tab} ---")
    print(f"  Fixed Budget : Rs. {ws_w.cell(tot_row, 11).value:,.0f} (Exact Same in Both)")
    print(f"  Total Leads  : Weighted = {ws_w.cell(tot_row, 10).value:>8,.0f}  |  Deep Learning = {ws_d.cell(tot_row, 10).value:>8,.0f}")
    print(f"  Valid Leads  : Weighted = {ws_w.cell(tot_row, 9).value:>8,.0f}  |  Deep Learning = {ws_d.cell(tot_row, 9).value:>8,.0f}")
    print(f"  Site Visits  : Weighted = {ws_w.cell(tot_row, 8).value:>8,.0f}  |  Deep Learning = {ws_d.cell(tot_row, 8).value:>8,.0f}")
    print(f"  Sales Units  : Weighted = {ws_w.cell(tot_row, 6).value:>8.1f}  |  Deep Learning = {ws_d.cell(tot_row, 6).value:>8.1f}")
