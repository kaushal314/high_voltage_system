def run_omc(mdf, file_name):
    """
    GUI-frame compatible OMC:
    - No glob/main/excel writing
    - Takes already-open MDF + file_name
    - NO Sw_ID / Sw_version (removed)
    - Returns: (sheet1_rows, sheet2_rows)
    """
    fname = file_name

    # ================================================================
    # OMC ROOT CAUSE SIGNAL LIST
    # ================================================================
    OMC_LIST = [
        "HVS_OmcActvDchaFail_CPC6",
        "HVS_OmcAirbComLost_CPC6",
        "HVS_OmcBrcFail_CPC6",
        "HVS_OmcBrcSemiCndctrErr_CPC6",
        "HVS_OmcChrngSwErr_CPC6",
        "HVS_OmcEptoSwErr_CPC6",
        "HVS_OmcFdiSemiCndctrErr_CPC6",
        "HVS_OmcKl30cErr_CPC6",
        "HVS_OmcPti1SemiCndctrErr_CPC6",
        "HVS_OmcPti2SemiCndctrErr_CPC6",
        "HVS_OmcSemiCndctrErr_CPC6",
    ]

    # ================================================================
    # OMC DISPLAY SIGNAL (ONLY THIS)
    # ================================================================
    OMC_DISPLAY = ["Displ_OneMoreChance"]

    # ================================================================
    # HELPERS
    # ================================================================
    def safe_samples(sig):
        try:
            p = sig.physical().samples
            if len(p):
                return p
        except:
            pass
        return sig.samples

    def find_sig(_mdf, name):
        name_l = str(name).lower()
        for full in _mdf.channels_db:
            full_l = full.lower()
            if full_l.endswith(name_l) or full_l.endswith("." + name_l):
                g, i = _mdf.channels_db[full][0]
                try:
                    return _mdf.get(full, group=g, index=i), full
                except:
                    return None, None
        return None, None

    # ================================================================
    # SHEET‑1: OMC ROOT CAUSE LOGIC
    # ================================================================
    def extract_omc_events(_mdf, _fname):
        rows = []

        for leaf in OMC_LIST:
            sig, full = find_sig(_mdf, leaf)
            if sig is None:
                continue

            t = sig.timestamps
            v = safe_samples(sig)

            last_val = None
            for i in range(len(v)):
                try:
                    fv = float(v[i])
                except:
                    continue
                ts = float(t[i])

                # only value 1,2,3
                if fv in (1, 2, 3):
                    # skip consecutive duplicates
                    if last_val == fv:
                        continue
                    last_val = fv

                    rows.append({
                        "MF4 Name": _fname,
                        "Timestamp": ts,
                        "OMC Signal": full,
                        "Value": fv,
                    })

        return rows

    # ================================================================
    # SHEET‑2: OMC DISPLAY SIGNAL ONLY
    # ================================================================
    def extract_omc_display(_mdf, _fname):
        out = []

        disp_sig, full = find_sig(_mdf, OMC_DISPLAY[0])
        if disp_sig is None:
            return out

        t = disp_sig.timestamps
        v = safe_samples(disp_sig)

        last3_prev = None

        for i in range(len(v)):
            ts = float(t[i])
            raw = str(v[i]).upper()

            if raw.startswith("B'") or raw.startswith('B"'):
                raw = raw[2:-1]

            last3 = raw[-3:]

            # keep only RED/AMB
            if last3 not in ("RED", "AMB"):
                continue

            # skip consecutive duplicates
            if last3 == last3_prev:
                continue
            last3_prev = last3

            out.append({
                "MF4 Name": _fname,
                "Timestamp": ts,
                "Display Signal": full,
                "Signal Value": raw,
                "Type": last3,
            })

        return out

    # ================================================================
    # PROCESS (single mf4 already opened as mdf)
    # ================================================================
    sheet1 = extract_omc_events(mdf, fname)
    sheet2 = extract_omc_display(mdf, fname)
    return sheet1, sheet2