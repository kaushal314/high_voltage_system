import os
import pandas as pd
from asammdf import MDF

# ============================================================
# INPUT FILES
# ============================================================

mf4_file = r"C:\Users\KAUSKUM\OneDrive - Daimler Truck\Pictures\hvil\HVS_HVIL_001_To check the HVS behaviour of HVIL SNA while vehicle in drive_T41631.mf4"

excel_file = r"C:\Users\KAUSKUM\Downloads\CPC_out_xls.xlsx"

output_csv = r"C:\Users\KAUSKUM\Downloads\SW_Version_Output1.csv"

# ============================================================
# SIGNAL FINDER
# ============================================================

def find_signal(channel_names, keyword):

    keyword = keyword.lower()

    # Exact suffix match
    for ch in channel_names:
        if ch.lower().endswith(keyword):
            return ch

    # Contains match
    for ch in channel_names:
        if keyword in ch.lower():
            return ch

    return None


# ============================================================
# LOAD MF4
# ============================================================

print("Loading MF4...")

mdf = MDF(mf4_file)

all_channels = list(mdf.channels_db.keys())

year_signal = find_signal(all_channels, "verswyear")
week_signal = find_signal(all_channels, "versswweek")
patch_signal = find_signal(all_channels, "versswpatchlev")

print("\nSignals Found")
print("Year  :", year_signal)
print("Week  :", week_signal)
print("Patch :", patch_signal)

if year_signal is None:
    raise Exception("VerSWYear signal not found")

if week_signal is None:
    raise Exception("VersSwWeek signal not found")

if patch_signal is None:
    raise Exception("VersSwPatchLev signal not found")

# ============================================================
# EXTRACT LAST VALUES
# ============================================================

year_value = int(float(mdf.get(year_signal).samples[-1]))
week_value = int(float(mdf.get(week_signal).samples[-1]))
patch_value = int(float(mdf.get(patch_signal).samples[-1]))

print("\nDecimal Values")
print("Year  =", year_value)
print("Week  =", week_value)
print("Patch =", patch_value)

# ============================================================
# DECIMAL -> HEX
# ============================================================

year_hex = f"{year_value:02X}"
week_hex = f"{week_value:02X}"
patch_hex = f"{patch_value:02X}"

# Used for lookup in Excel
lookup_value = f"{year_hex}/{week_hex}/{patch_hex}"

# Used for CSV so Excel does NOT convert to date
csv_output = f'="{lookup_value}"'

print("\nGenerated Output")
print(lookup_value)

# ============================================================
# SEARCH CPC6 SHEET
# ============================================================

print("\nSearching CPC6 Sheet...")

sw_version = "NOT_FOUND"

df = pd.read_excel(
    excel_file,
    sheet_name="CPC6",
    header=None,
    dtype=str
).fillna("")

rows, cols = df.shape

found = False

for r in range(rows):

    for c in range(cols):

        cell_value = str(df.iat[r, c]).strip()

        if cell_value.upper() == lookup_value.upper():

            if c + 1 < cols:
                sw_version = str(df.iat[r, c + 1]).strip()

            print(f"FOUND -> Row={r+1}, Col={c+1}")

            found = True
            break

    if found:
        break

# ============================================================
# RESULT
# ============================================================

print("\n========================================")
print("MF4 FILE   :", os.path.basename(mf4_file))
print("OUTPUT     :", lookup_value)
print("SW VERSION :", sw_version)
print("========================================")

# ============================================================
# SAVE CSV
# ============================================================

result_df = pd.DataFrame([
    {
        "MF4_file": os.path.basename(mf4_file),
        "Sw_ID": csv_output,
        "Sw_version": sw_version
    }
])

result_df.to_csv(
    output_csv,
    index=False,
    encoding="utf-8-sig"
)

print(f"\n✅ CSV Saved : {output_csv}")