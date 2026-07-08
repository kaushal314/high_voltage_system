def run_shutoff(mdf, file_name):
    """
    GUI-frame compatible Shutoff logic:
    - No glob/main/excel writing
    - Takes already-open MDF + file name
    - NO Sw_ID / Sw_version (removed)
    - No numpy usage (replaced searchsorted with manual binary search)
    - Returns: (sheet1_rows, sheet2_rows)
    """
    import os  # kept (used for basename)
    fname = file_name

    MAIN_SHUTOFF = [
        "hvs_o_HvsShutOffStatNumCpc6_u8",
        "HVS_ShutOffStatNum_CPC6"
    ]

    NRM_SIG = ["HVS_ShutOffNrm_CPC6"]
    REV_SIG = ["HVS_ShutOffRev_CPC6"]
    EMG_SIG = ["HVS_ShutoffEmg_CPC6"]

    DISPLAY_LIST = [
        "Displ_Airbag_NoInfo","Displ_BMM_CommLost","Displ_BRC_Fail","Displ_Contcr_Weld",
        "Displ_Crash_Drvng","Displ_Crash_Standstill","Displ_ChCntcWldInletCvrNotDet",
        "Displ_HV_Decomm_Rtn_Stat","Displ_HV_Decomm_Rtn_Volt",
        "Displ_HvEmgShutOffCntdwnTimer","Displ_HvEmgShutOffCntdwnTrig",
        "Displ_HvServDiscnt_Stat","Displ_HVS_Start",
        "Displ_HVTelltale_Amber","Displ_HVTelltale_Red","DisplRedPwrWarn_Rq",
        "Displ_EmStop_Stat","Displ_EPTO_Err","Displ_HV_Stat","Displ_HVIL_Err",
        "Displ_Iso_Fail","Displ_IsoQuicktest_Fail","Displ_Iso_Warn","Displ_KL30C_Err",
        "Displ_OneMoreChance","Displ_Precharge_Err"
    ]

    # ============================================================
    # HELPERS (no numpy)
    # ============================================================
    def safe_samples(sig):
        try:
            p = sig.physical().samples
            if len(p):
                return p
        except:
            pass
        return sig.samples

    def safe_float(v):
        try:
            return float(v)
        except:
            return None

    def find_by_leaf(_mdf, leaflist):
        for leaf in leaflist:
            L = str(leaf).lower()
            for full in _mdf.channels_db:
                fl = full.lower()
                if fl.endswith(L) or fl.endswith("." + L):
                    g, i = _mdf.channels_db[full][0]
                    try:
                        return _mdf.get(full, group=g, index=i), full
                    except:
                        return None, None
        return None, None

    def right_index(t_list, t_query):
        """index of first element > t_query (bisect_right)"""
        lo, hi = 0, len(t_list)
        while lo < hi:
            mid = (lo + hi) // 2
            if t_list[mid] <= t_query:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def value_at(sig, ts):
        """
        Similar behavior to old code (np.searchsorted):
        - takes first sample at timestamp >= ts
        - if beyond end => None
        """
        if sig is None:
            return None
        t = sig.timestamps
        v = safe_samples(sig)
        if len(v) == 0:
            return None

        # want left insertion point (bisect_left)
        lo, hi = 0, len(t)
        while lo < hi:
            mid = (lo + hi) // 2
            if t[mid] < ts:
                lo = mid + 1
            else:
                hi = mid
        idx = lo

        return v[idx] if idx < len(v) else None

    def last_token(raw):
        raw = str(raw).upper()
        if raw.startswith("B'") or raw.startswith('B"'):
            raw = raw[2:-1]
        return raw.split("_")[-1]

    # ===================================================================
    # SHEET‑1: Shutoff Event Detection
    # ===================================================================
    def detect_shutoff_events(sig):
        t = sig.timestamps
        v = safe_samples(sig)
        events = []
        i = 0

        while i < len(v):
            start = None
            while i < len(v):
                if safe_float(v[i]) in (21, 22):  # start
                    start = float(t[i])
                    i += 1
                    break
                i += 1
            if start is None:
                break

            end = None
            saw41 = False
            while i < len(v):
                x = safe_float(v[i])
                if x == 6:
                    end = float(t[i])
                    i += 1
                    break
                if x == 41:
                    saw41 = True
                if saw41 and x == 1:
                    end = float(t[i])
                    i += 1
                    break
                i += 1

            events.append((start, end))

        return events

    # ===================================================================
    # SHUTOFF‑TYPE LOGIC (TRIGGERED AT STATE = 22)
    # ===================================================================
    def detect_shutoff_type(_mdf, ts):
        reasons = []
        for label, leaf in [
            ("Normal Shutoff", NRM_SIG),
            ("Reversible Shutoff", REV_SIG),
            ("Emergency Shutoff", EMG_SIG),
        ]:
            sig, _ = find_by_leaf(_mdf, leaf)
            val = value_at(sig, ts)
            if val is None:
                continue
            token = last_token(val)
            if token == "ACTIVE":
                reasons.append(label)

        return "NA" if not reasons else ", ".join(reasons)

    # ===================================================================
    # Discharge fail
    # ===================================================================
    def discharge_fail(sig):
        for vv in safe_samples(sig):
            fv = safe_float(vv)
            if fv in (4, 41, 42):
                return "YES"
        return "NO"

    # ===================================================================
    # SHEET‑2: RED/AMB logic + dedupe
    # ===================================================================
    def extract_red_amb(_mdf, _fname, main_sig):
        out = []
        t_main = main_sig.timestamps
        v_main = safe_samples(main_sig)

        disp = {}
        for leaf in DISPLAY_LIST:
            sig, full = find_by_leaf(_mdf, [leaf])
            if sig:
                disp[full] = (sig.timestamps, safe_samples(sig))

        last_val = {full: None for full in disp}

        for i in range(len(v_main)):
            state = safe_float(v_main[i])
            ts = float(t_main[i])

            if state in (1, 7):  # ignore idle states
                continue

            for full, (td, vd) in disp.items():
                # old: idx=np.searchsorted(td,ts) -> left insertion
                # implement bisect_left:
                lo, hi = 0, len(td)
                while lo < hi:
                    mid = (lo + hi) // 2
                    if td[mid] < ts:
                        lo = mid + 1
                    else:
                        hi = mid
                idx = lo

                if idx >= len(vd):
                    continue

                raw = str(vd[idx]).upper()
                if raw.startswith("B'") or raw.startswith('B"'):
                    raw = raw[2:-1]

                last3 = raw[-3:]
                if last3 not in ("RED", "AMB"):
                    continue

                if last_val[full] == last3:
                    continue

                last_val[full] = last3

                out.append({
                    "MF4 Name": _fname,
                    "Timestamp": ts,
                    "Signal Name": full,
                    "Signal Value": raw,
                    "Type": last3
                })

        return out

    # ===================================================================
    # MAIN
    # ===================================================================
    main_sig, _ = find_by_leaf(mdf, MAIN_SHUTOFF)
    if main_sig is None:
        return [], []

    events = detect_shutoff_events(main_sig)

    sheet1 = []
    for st, et in events:
        dt = (et - st) if (st is not None and et is not None) else None
        reason = detect_shutoff_type(mdf, st)
        disc = discharge_fail(main_sig)

        sheet1.append({
            "MF4_file": os.path.basename(fname),
            "Shutoff Start": st,
            "Shutoff End": et,
            "Duration (dtShutoff)": dt,
            "Shutoff Reason": reason,
            "Active Discharge Failed?": disc
        })

    sheet2 = extract_red_amb(mdf, fname, main_sig)
    return sheet1, sheet2