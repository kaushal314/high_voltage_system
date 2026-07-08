import os
import glob
import pandas as pd
from asammdf import MDF

# ================= PATH =================
MF4_FOLDER = r"C:\Users\KAUSKUM\OneDrive - Daimler Truck\Pictures\smoke"
MF4_PATTERNS = ["*.mf4", "*.MF4"]
OUTPUT_EXCEL = os.path.join(MF4_FOLDER, "result.xlsx")

MAX_TS_COLUMNS = 1000
# =======================================

# ================= USER INPUT =================
TARGET_SIGNAL = input("Enter signal name: ").strip()

TARGET_VALUE_STR = input("Enter STRING value (press Enter to skip): ").strip()
TARGET_VALUE_NUM_RAW = input("Enter NUMERIC value (press Enter to skip): ").strip()

if TARGET_VALUE_STR == "" and TARGET_VALUE_NUM_RAW == "":
    print("❌ At least one value must be provided")
    exit(1)

if TARGET_VALUE_STR != "":
    TARGET_VALUE_STR = TARGET_VALUE_STR.upper()
else:
    TARGET_VALUE_STR = None

if TARGET_VALUE_NUM_RAW != "":
    try:
        TARGET_VALUE_NUM = float(TARGET_VALUE_NUM_RAW)
        if TARGET_VALUE_NUM.is_integer():
            TARGET_VALUE_NUM = int(TARGET_VALUE_NUM)
    except:
        print("❌ Invalid numeric value")
        exit(1)
else:
    TARGET_VALUE_NUM = None
# =============================================


def try_float(x):
    try:
        return float(x)
    except:
        return None


def normalize_value(x):
    if x is None:
        return ""

    if isinstance(x, (bytes, bytearray)):
        try:
            x = x.decode("utf-8", errors="ignore")
        except:
            x = str(x)

    return str(x).strip().upper()


def find_signal_occurrences(mdf, name):
    out = []

    if name in mdf.channels_db:
        for g, i in mdf.channels_db[name]:
            out.append((name, g, i))
        return out

    suffix = "." + name
    for key, occs in mdf.channels_db.items():
        if key.endswith(suffix):
            for g, i in occs:
                out.append((key, g, i))

    return out


def value_match(sample):
    fv = try_float(sample)

    if TARGET_VALUE_NUM is not None and fv is not None:
        if int(round(fv)) == int(round(TARGET_VALUE_NUM)):
            return TARGET_VALUE_NUM

    if TARGET_VALUE_STR is not None:
        if normalize_value(sample) == normalize_value(TARGET_VALUE_STR):
            return TARGET_VALUE_STR

    return None


def find_transitions(sig):
    t = sig.timestamps

    try:
        v = sig.physical().samples
        if len(v) == 0:
            v = sig.samples
    except:
        v = sig.samples

    ts_list = []
    prev_match = None
    first_value = None

    for i in range(len(t)):
        matched_val = value_match(v[i])

        if matched_val is not None:

            # value change detect
            if prev_match != matched_val:
                ts_list.append(float(t[i]))

                if first_value is None:
                    first_value = matched_val

            prev_match = matched_val
        else:
            prev_match = None

    return first_value, ts_list[:MAX_TS_COLUMNS]


# ================= MAIN =================
rows = []
max_ts = 0

files = []
for p in MF4_PATTERNS:
    files.extend(glob.glob(os.path.join(MF4_FOLDER, p)))

files = sorted(set(files))

for fp in files:
    fname = os.path.basename(fp)

    try:
        mdf = MDF(fp)
    except:
        continue

    occs = find_signal_occurrences(mdf, TARGET_SIGNAL)

    for full_name, g, i in occs:
        try:
            sig = mdf.get(name=full_name, group=g, index=i)

            value, ts_list = find_transitions(sig)

            if ts_list:
                max_ts = max(max_ts, len(ts_list))

                row = {
                    "MF4 Name": fname,
                    "Signal Name": full_name,
                    "Value": value
                }

                for idx, ts in enumerate(ts_list, start=1):
                    row[f"Timestamp{idx}"] = ts

                rows.append(row)

        except:
            pass

    mdf.close()

df = pd.DataFrame(rows)

# fill missing columns
for i in range(1, max_ts + 1):
    col = f"Timestamp{i}"
    if col not in df.columns:
        df[col] = ""

# column order fix
ordered_cols = ["MF4 Name", "Signal Name", "Value"] + \
               [f"Timestamp{i}" for i in range(1, max_ts + 1)]

df = df[ordered_cols]

df = df.sort_values(["MF4 Name", "Signal Name"])

df.to_excel(OUTPUT_EXCEL, index=False)

print("\n✅ DONE")
print("Rows:", len(df))
print("Excel:", OUTPUT_EXCEL)