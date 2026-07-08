import pandas as pd

def run_signal(mdf, file_name, TARGET_SIGNAL, TARGET_VALUE_STR=None, TARGET_VALUE_NUM=None):

    rows = []
    MAX_TS_COLUMNS = 1000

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

        s = str(x).strip().upper()
        s = s.replace("_", " ")
        s = " ".join(s.split())
        return s

    def find_signal_occurrences(mdf, name):
        # ✅ exact + suffix
        if name in mdf.channels_db:
            return mdf.channels_db[name]

        suffix = "." + name
        out = []
        for key, occs in mdf.channels_db.items():
            if key.endswith(suffix):
                out.extend(occs)

        return out

    def value_match(sample):
        fv = try_float(sample)

        # ✅ numeric match
        if TARGET_VALUE_NUM is not None and fv is not None:
            if int(round(fv)) == int(round(TARGET_VALUE_NUM)):
                return sample

        # ✅ string match (full + last word)
        if TARGET_VALUE_STR:
            user_str = normalize_value(TARGET_VALUE_STR)
            sample_str = normalize_value(sample)

            # full match
            if sample_str == user_str:
                return sample

            # last word match
            parts = sample_str.split()
            if parts and parts[-1] == user_str:
                return sample

        return None

    def find_transitions_by_value(sig):

        t = sig.timestamps

        try:
            v = sig.physical().samples
            if len(v) == 0:
                v = sig.samples
        except:
            v = sig.samples

        value_map = {}
        prev_match = None

        for i in range(len(t)):
            matched_val = value_match(v[i])

            if matched_val is not None:

                # ✅ first occurrence after change
                if prev_match != matched_val:
                    if matched_val not in value_map:
                        value_map[matched_val] = []

                    value_map[matched_val].append(float(t[i]))

                prev_match = matched_val
            else:
                prev_match = None

        return value_map

    # ================= RUN =================
    occs = find_signal_occurrences(mdf, TARGET_SIGNAL)

    if not occs:
        return rows

    # ✅ ONLY FIRST SIGNAL INSTANCE
    g, i = occs[0]

    try:
        sig = mdf.get(group=g, index=i)

        value_map = find_transitions_by_value(sig)

        for val, ts_list in value_map.items():

            if ts_list:
                row = {
                    "MF4 Name": file_name,
                    "Signal Name": TARGET_SIGNAL,
                    "Value": val
                }

                for idx, ts in enumerate(ts_list[:MAX_TS_COLUMNS], start=1):
                    row[f"Timestamp{idx}"] = ts

                rows.append(row)

    except Exception:
        pass

    return rows