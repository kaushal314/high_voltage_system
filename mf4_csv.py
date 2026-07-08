from asammdf import MDF
import pandas as pd

MF4_FILE = r"C:\Users\KAUSKUM\Videos\hv\Function Test_R2601 initial_FCN_TC_051.MF4"
OUTPUT_CSV = r"C:\Users\KAUSKUM\Videos\hv\Function Test_R2601 initial_FCN_TC_051.csv"

# ==========================================================
# REQUIRED SIGNALS
# ==========================================================

TARGET_SIGNALS = [
    "IGNSWSTAT",
    "HVILSTATNUM",
    "KL30CSTATNUM",
    "ISOSTATNUM",
    "PRECHRGSTATNUM",
    "HVBCONTSTAT",
    "HVRDYCPC6",
    "FLGLONGTEST"
]

# ==========================================================
# NORMALIZE
# ==========================================================

def normalize_signal(sig):

    sig = str(sig).upper()

    for txt in [
        "SIGNAL::",
        "BACKBONE_CAN.",
        "CPC6_XCP.",
        "CAN4.",
        "SCA_C2.",
        "CGWCE.",
        "MULTIPLE SENDERS."
    ]:
        sig = sig.replace(txt, "")

    sig = sig.replace("_", "")
    sig = sig.replace(".", "")
    sig = sig.replace(" ", "")

    return sig


# ==========================================================
# CLEAN VALUE
# ==========================================================

def clean_value(v):

    if isinstance(v, (bytes, bytearray)):
        try:
            return v.decode("utf-8", errors="ignore")
        except:
            return str(v)

    return v


# ==========================================================
# FIND BEST SIGNAL
# ==========================================================

def get_best_signal(mdf, target):

    target_norm = normalize_signal(target)

    candidates = []

    for sig in mdf.channels_db.keys():

        sig_norm = normalize_signal(sig)

        if target_norm not in sig_norm:
            continue

        try:

            grp, idx = mdf.channels_db[sig][0]

            channel = mdf.get(
                group=grp,
                index=idx
            )

            samples = channel.samples

            sample_count = len(samples)

            changes = 0

            if sample_count > 1:

                prev = str(samples[0])

                for val in samples[1:]:

                    cur = str(val)

                    if cur != prev:
                        changes += 1

                    prev = cur

            score = 0

            sig_upper = sig.upper()

            # Prefer XCP
            if "XCP" in sig_upper:
                score += 100000

            # Avoid CAN
            if "CAN" in sig_upper:
                score -= 50000

            # Prefer more changes
            score += changes * 100

            # Prefer more samples
            score += sample_count

            candidates.append(
                (
                    score,
                    sig,
                    sample_count,
                    changes
                )
            )

        except:
            pass

    if not candidates:
        return None

    candidates.sort(
        key=lambda x: x[0],
        reverse=True
    )

    best = candidates[0]

    print("\n------------------------------------------------")
    print("TARGET :", target)
    print("SELECTED :", best[1])
    print("SAMPLES  :", best[2])
    print("CHANGES  :", best[3])
    print("------------------------------------------------")

    return best[1]


# ==========================================================
# OPEN MF4
# ==========================================================

mdf = MDF(MF4_FILE)

selected_signals = {}

print("\n==============================")
print("BEST SIGNALS SELECTED")
print("==============================")

for target in TARGET_SIGNALS:

    sig = get_best_signal(
        mdf,
        target
    )

    if sig is not None:
        selected_signals[target] = sig

# ==========================================================
# EXTRACT
# ==========================================================

all_dfs = []

for target, actual_signal in selected_signals.items():

    try:

        grp, idx = mdf.channels_db[actual_signal][0]

        signal = mdf.get(
            group=grp,
            index=idx
        )

        try:
            values = signal.physical().samples
        except:
            values = signal.samples

        df = pd.DataFrame({
            "Timestamp": signal.timestamps,
            actual_signal: [
                clean_value(v)
                for v in values
            ]
        })

        all_dfs.append(df)

        print("Extracted :", actual_signal)

    except Exception as e:

        print("Failed :", actual_signal)
        print(e)

if not all_dfs:
    raise Exception("No signals extracted")

# ==========================================================
# MERGE
# ==========================================================

# ==========================================================
# MERGE ALL SIGNALS
# ==========================================================

result = all_dfs[0]

for df in all_dfs[1:]:

    result = pd.merge(
        result,
        df,
        on="Timestamp",
        how="outer"
    )

# ==========================================================
# SORT
# ==========================================================

result = result.sort_values("Timestamp")

# Existing values propagate
result = result.ffill()

# ==========================================================
# CREATE CONTINUOUS TIMELINE (1 ms)
# ==========================================================

result["Timestamp"] = result["Timestamp"].astype(float)
result["Timestamp"] = result["Timestamp"].round(3)

start_ms = int(round(result["Timestamp"].min() * 1000))
end_ms   = int(round(result["Timestamp"].max() * 1000))

continuous_time = pd.DataFrame({
    "Timestamp": pd.RangeIndex(
        start=start_ms,
        stop=end_ms + 1,
        step=1
    ) / 1000.0
})

# ==========================================================
# MERGE WITH COMPLETE TIMELINE
# ==========================================================

result = pd.merge(
    continuous_time,
    result,
    on="Timestamp",
    how="left"
)

# ==========================================================
# FILL NEWLY CREATED ROWS
# ==========================================================

result = result.ffill()

result.reset_index(
    drop=True,
    inplace=True
)

# ==========================================================
# SAVE
# ==========================================================

result.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

mdf.close()

print("\n=================================")
print("CSV SAVED")
print("Rows :", len(result))
print("File :", OUTPUT_CSV)
print("=================================")

print("\nColumns:")

for col in result.columns:
    print(col)