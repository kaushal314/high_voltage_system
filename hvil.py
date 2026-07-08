def run_hvil(mdf, file_name):
    """
    GUI-frame compatible HVIL logic (same style as run_omc):
    - No glob/main/excel writing
    - Takes already-open MDF + file name
    - Adds SW_ID and SW_version (same logic as OMC)
    - Returns one list of dict rows for sheet: "HVIL_Display_RootCause"
    """
    fname = file_name

    # ============================================================
    # CONFIG
    # ============================================================
    HVIL_STATUS_SIGNALS = [
        "HVIL_Loop1_Stat_MWCU",
        "HVIL_Loop2_Stat_MWCU",
        "HVIL_Loop3_Stat_MWCU",
        "VehSide_HVIL_Stat_EPTO",
        "HVB_HVIL_Stat",
        "HVIL_DCL_Stat_DCLce",
        "HVIL_Loop1_Stat_DCCB1",
        "HVIL_Loop2_Stat_DCCB1",
        "HVIL_Loop3_Stat_DCCB1",
        "HVIL_VehSide_Stat_DCCB1",
        "HVIL_Stat_BRCce",
        "HVIL_Stat_PTIce1",
        "HVIL_Stat_PTIce2",
    ]

    # ============================================================
    # SW VERSION LOGIC (same as OMC)
    # ============================================================
    def find_signal(channel_names, keyword):
        keyword = keyword.lower()
        for ch in channel_names:
            if ch.lower().endswith(keyword):
                return ch
        for ch in channel_names:
            if keyword in ch.lower():
                return ch
        return None

    def get_sw_version_info(_mdf, excel_file):
        try:
            import pandas as pd  # local import; remove if app already imports pd globally

            all_channels = list(_mdf.channels_db.keys())

            year_signal = find_signal(all_channels, "verswyear")
            week_signal = find_signal(all_channels, "versswweek")
            patch_signal = find_signal(all_channels, "versswpatchlev")

            if not year_signal or not week_signal or not patch_signal:
                return "", ""

            year_value = int(float(_mdf.get(year_signal).samples[-1]))
            week_value = int(float(_mdf.get(week_signal).samples[-1]))
            patch_value = int(float(_mdf.get(patch_signal).samples[-1]))

            sw_id = f"{year_value:02X}/{week_value:02X}/{patch_value:02X}"
            sw_version = "NOT_FOUND"

            df = pd.read_excel(
                excel_file,
                sheet_name="CPC6",
                header=None,
                dtype=str
            ).fillna("")

            rows, cols = df.shape
            for r in range(rows):
                for c in range(cols):
                    value = str(df.iat[r, c]).strip()
                    if value.upper() == sw_id.upper():
                        if c + 1 < cols:
                            sw_version = str(df.iat[r, c + 1]).strip()
                        return sw_id, sw_version

            return sw_id, sw_version
        except:
            return "", ""

    CPC_EXCEL_FILE = r"C:\Users\KAUSKUM\Downloads\CPC_out_xls.xlsx"
    sw_id, sw_version = get_sw_version_info(mdf, CPC_EXCEL_FILE)

    # ============================================================
    # HELPERS (no numpy)
    # ============================================================
    def norm_str(v):
        try:
            if isinstance(v, (bytes, bytearray)):
                v = v.decode("utf-8", errors="ignore")
        except:
            pass
        return str(v).replace("\x00", "").strip().upper()

    def try_float(v):
        try:
            return float(v)
        except:
            return None

    def best_samples(sig):
        try:
            p = sig.physical().samples
            if len(p):
                return p
        except:
            pass
        return sig.samples

    def build_base_map(_mdf):
        base_map = {}
        for full_name, occs in _mdf.channels_db.items():
            base = full_name.split("::")[-1].split(".")[-1]
            base_map.setdefault(base, []).extend(
                [{"name": full_name, "group": int(g), "index": int(i)} for g, i in occs]
            )
        return base_map

    def get_sig(_mdf, occ):
        try:
            return _mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])
        except:
            return None

    def value_at_or_before(t_list, v_list, t_query):
        # manual "searchsorted right - 1" without numpy
        lo, hi = 0, len(t_list)
        while lo < hi:
            mid = (lo + hi) // 2
            if t_list[mid] <= t_query:
                lo = mid + 1
            else:
                hi = mid
        idx = lo - 1
        if idx < 0:
            idx = 0
        if idx >= len(v_list):
            idx = len(v_list) - 1
        return v_list[idx]

    def get_value_at(sig, t_query):
        try:
            t = sig.timestamps
            v = best_samples(sig)
            if not len(v):
                return None
            return value_at_or_before(t, v, t_query)
        except:
            return None

    def get_enum(val):
        s = norm_str(val)
        if "_" in s:
            return s.split("_")[-1]
        return s

    def is_closed(val):
        enum_val = get_enum(val)
        if enum_val == "CLOSED":
            return True
        fv = try_float(val)
        if fv is not None:
            return int(round(fv)) == 1
        return False

    # ============================================================
    # CORE LOGIC
    # ============================================================
    base_map = build_base_map(mdf)

    disp_occs = base_map.get("Displ_HVIL_Err", [])
    if not disp_occs:
        return []

    sig_disp = get_sig(mdf, disp_occs[0])
    if sig_disp is None:
        return []

    t_disp = sig_disp.timestamps
    v_disp = best_samples(sig_disp)

    # KL30c (optional)
    kl30c_occs = base_map.get("HVB_KL30c_Stat", [])
    sig_kl30c = get_sig(mdf, kl30c_occs[0]) if kl30c_occs else None

    # Prepare HVIL status signals that exist
    hvil_sigs = []
    for nm in HVIL_STATUS_SIGNALS:
        for occ in base_map.get(nm, []):
            s = get_sig(mdf, occ)
            if s is not None:
                hvil_sigs.append((nm, s))

    rows = []

    # ----------------------------
    # Part A: Display AMB/RED rootcause logic
    # ----------------------------
    prev_states = {}
    active_display = False
    amb_red_found = False

    for i in range(len(t_disp)):
        t_event = float(t_disp[i])
        enum_disp = get_enum(v_disp[i])

        if enum_disp in ("AMB", "RED"):
            amb_red_found = True
            if not active_display:
                prev_states.clear()
            active_display = True
        else:
            active_display = False
            prev_states.clear()
            continue

        # KL30c state at same timestamp
        kl30c_open = False
        if sig_kl30c is not None:
            kl_val = get_value_at(sig_kl30c, t_event)
            if kl_val is not None and (not is_closed(kl_val)):
                kl30c_open = True

        for name, sig in hvil_sigs:
            val = get_value_at(sig, t_event)
            if val is None:
                continue

            state = get_enum(val)
            is_fail = not is_closed(val)
            prev_state = prev_states.get(name)

            if is_fail and prev_state != state:
                reason = "Service Disconnect Pressed" if kl30c_open else "HVIL Open"
                rows.append({
                    "MF4 Name": fname,
                    "Sw_ID": sw_id,
                    "Sw_version": sw_version,
                    "Time (s)": t_event,
                    "Display State": enum_disp,
                    "Signal": name,
                    "Raw Value": val,
                    "State": state,
                    "Failure Reason": reason,
                })

            prev_states[name] = state

    # If AMB/RED never happened => No Failure row
    if not amb_red_found:
        rows.append({
            "MF4 Name": fname,
            "Sw_ID": sw_id,
            "Sw_version": sw_version,
            "Time (s)": "NA",
            "Display State": "NA",
            "Signal": "NA",
            "Raw Value": "NA",
            "State": "NA",
            "Failure Reason": "No Failure",
        })

    # ----------------------------
    # Part B: Transient glitches (CLOSED -> FAIL before display reacts)
    # ----------------------------
    for nm in HVIL_STATUS_SIGNALS:
        for occ in base_map.get(nm, []):
            sig = get_sig(mdf, occ)
            if sig is None:
                continue

            t = sig.timestamps
            v = best_samples(sig)
            if len(v) == 0:
                continue

            prev_state = None

            for j in range(len(v)):
                val = v[j]
                state = get_enum(val)
                is_fail = not is_closed(val)

                if prev_state is not None and is_fail and prev_state == "CLOSED":
                    t_event = float(t[j])

                    disp_val = get_value_at(sig_disp, t_event)
                    disp_state = get_enum(disp_val) if disp_val is not None else ""

                    if disp_state not in ("AMB", "RED"):
                        kl30c_open = False
                        if sig_kl30c is not None:
                            kl_val = get_value_at(sig_kl30c, t_event)
                            if kl_val is not None and (not is_closed(kl_val)):
                                kl30c_open = True

                        reason = "Service Disconnect Pressed" if kl30c_open else "Transient HVIL glitch (pre-display)"

                        rows.append({
                            "MF4 Name": fname,
                            "Sw_ID": sw_id,
                            "Sw_version": sw_version,
                            "Time (s)": t_event,
                            "Display State": disp_state,
                            "Signal": nm,
                            "Raw Value": val,
                            "State": state,
                            "Failure Reason": reason,
                        })

                prev_state = state

    return rows