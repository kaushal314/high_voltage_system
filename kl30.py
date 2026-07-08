def run_kl30c(mdf, file_name):
    """
    GUI-frame compatible (same style as run_omc):
    - No folder/glob/main/excel writing
    - Takes already-open MDF + file_name
    - Returns two outputs: timing_rows, rca_rows
      (GUI can write them to two sheets: "Timing", "RCA")

    As requested:
    - No imports like numpy/math/re
    - Adds SW_ID and Sw_version (OMC style) using CPC excel lookup
      NOTE: Excel read needs a library; using pandas INSIDE the SW helper only.
            If you don't want pandas at all, tell me and I will switch to openpyxl.
    """
    fname = file_name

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
            import pandas as pd  # only for excel lookup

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

            rcount, ccount = df.shape
            for r in range(rcount):
                for c in range(ccount):
                    value = str(df.iat[r, c]).strip()
                    if value.upper() == sw_id.upper():
                        if c + 1 < ccount:
                            sw_version = str(df.iat[r, c + 1]).strip()
                        return sw_id, sw_version

            return sw_id, sw_version
        except:
            return "", ""

    CPC_EXCEL_FILE = r"C:\Users\KAUSKUM\Downloads\CPC_out_xls.xlsx"
    sw_id, sw_version = get_sw_version_info(mdf, CPC_EXCEL_FILE)

    # ---------------- SIGNAL LISTS ----------------
    IGN_SIGNALS = [
        "IgnSw_Stat_SCA",
        "Backbone_CAN.IgnSw_Stat_SCA",
        "SCA_C2.IgnSw_Stat_SCA",
        "CAN4.SCA_C2.IgnSw_Stat_SCA",
    ]

    KL30C_SIGNALS = [
        "Backbone_CAN.HVS_KL30cStatNum_CPC6",
        "HVS_KL30cStatNum_CPC6",
        "CPC6_XCP.hvs_o_HvsKL30cStatNumCpc6_u8",
        "hvs_o_HvsKL30cStatNumCpc6_u8",
    ]

    REL_RQ_SIGNALS = [
        "hvs_o_KL30cRelReq_u8",
        "CPC6_XCP.hvs_o_KL30cRelReq_u8",
        "hvs_o_KL30cRelReq_u2",
        "CPC6_XCP.hvs_o_KL30cRelReq_u2",
        "HV_KL30cRel_Req",
        "HV_KL3OcRel_Req",
    ]

    COMP_SIGNALS = [
        "HVB_KL30c_Stat", "KL30c_Stat_BRCce", "KL30c_Stat_DCLce",
        "KL30c_Stat_DCCB1", "KL30c_Stat_DCCB2", "KL30c_Stat_DCCB4",
        "KL30c_Stat_MWCU", "KL30c_Stat_PTIce1", "KL30c_Stat_PTIce2",
        "KL30c_Stat_MPTO1", "KL30c_Stat_MPTO2", "KL30c_Stat_XPTO1",
        "KL30c_Stat_XPTO2", "KL30c_Status_API1_TIO",
        "THM_KL30c_Status_FDI", "THM_KL30c_Status_FDI2",
    ]

    FLAG_MAP = {
        "dccb1": ["hvs_m_FlgDCCB1Present"],
        "dccb2": ["hvs_m_FlgDCCB2Present"],
        "mwcu":  ["hvs_m_FlgMwcu1Present", "hvs_m_FlgMwcu2Present"],
        "ptice1": ["hvs_m_FlgPti1Present"],
        "ptice2": ["hvs_m_FlgPti2Present"],
        "brcce": ["hvs_m_FlgBRCPresent"],
        "api1":  ["hvs_m_FlgApi1Present"],
        "tio":   ["hvs_m_FlgApi1Present"],
        "fdi2":  ["hvs_m_FlgFtFan2Present"],
        "dccb4": ["hvs_m_FlgDccb4Present"],
        "mpto1": ["hvs_m_FlgMpto1Present"],
        "mpto2": ["hvs_m_FlgMpto2Present"],
        "xpto1": ["hvs_m_FlgEptoGav1Present"],
        "xpto2": ["hvs_m_FlgEptoGav2Present"],
    }

    # ---------------- BASIC HELPERS ----------------
    def try_float(x):
        try:
            return float(x)
        except:
            return None

    def norm(name):
        name = str(name).upper()
        if "::" in name:
            name = name.split("::")[-1]
        if "." in name:
            name = name.split(".")[-1]
        return name.replace("_", "")

    def find_occ(_mdf, names):
        occs = []
        seen = set()
        bases = [norm(n) for n in names]
        for key, vals in _mdf.channels_db.items():
            k = norm(key)
            if any(b in k for b in bases):
                for v in vals:
                    ident = (key, int(v[0]), int(v[1]))
                    if ident not in seen:
                        occs.append(ident)
                        seen.add(ident)
        return occs

    def get_sig(_mdf, n, g, i):
        try:
            return _mdf.get(name=n, group=g, index=i)
        except:
            return None

    def value_at_or_before(ts, vs, t_query):
        lo, hi = 0, len(ts)
        while lo < hi:
            mid = (lo + hi) // 2
            if ts[mid] <= t_query:
                lo = mid + 1
            else:
                hi = mid
        idx = lo - 1
        if idx < 0:
            idx = 0
        if idx >= len(vs):
            idx = len(vs) - 1
        return vs[idx]

    def get_value_at_time(sig, t):
        try:
            ts = sig.timestamps
            vs = sig.samples
            if len(ts) == 0:
                return None
            return value_at_or_before(ts, vs, t)
        except:
            return None

    def to_text(val):
        if val is None:
            return ""
        if isinstance(val, (bytes, bytearray)):
            try:
                return val.decode("utf-8", errors="ignore").strip("\x00").strip()
            except:
                return str(val)
        return str(val)

    def tail_token_from_set(val, allowed_set):
        s = to_text(val).replace("\x00", "").strip().upper()
        if not s:
            return ""
        tok = s.split("_")[-1].strip()
        return tok if tok in allowed_set else ""

    def get_comp_state(val):
        return tail_token_from_set(val, {"OPEN", "CLOSED", "SNA", "ERR"})

    def get_rel_token(val):
        fv = try_float(val)
        if fv is not None:
            if int(round(fv)) == 0:
                return "NRQ"
            if int(round(fv)) == 1:
                return "RQ"
        return tail_token_from_set(val, {"NRQ", "RQ", "SNA", "ERR"})

    def is_ign_on(v):
        fv = try_float(v)
        return (fv is not None and int(round(fv)) in (2, 3)) or ("ON" in to_text(v).upper())

    # ---------------- TIMING HELPERS ----------------
    def get_transitions(sig):
        trans = []
        prev = None
        for t, v in zip(sig.timestamps, sig.samples):
            val = try_float(v)
            if val is None:
                continue
            val = int(round(val))
            if val != prev:
                trans.append((val, float(t)))
                prev = val
        return trans

    def detect_ign_edges(sig):
        edges = []
        if len(sig.samples) == 0:
            return edges
        prev = is_ign_on(sig.samples[0])
        for i in range(1, len(sig.samples)):
            cur = is_ign_on(sig.samples[i])
            if (not prev) and cur:
                edges.append(float(sig.timestamps[i]))
            prev = cur
        return edges

    def ign_valid(_mdf, ign_occs, t1, t2):
        for n, g, i in ign_occs:
            sig = get_sig(_mdf, n, g, i)
            if sig:
                for t, v in zip(sig.timestamps, sig.samples):
                    if t1 <= t <= t2 and (not is_ign_on(v)):
                        return False
        return True

    # ---------------- RCA: REL & FLAG ----------------
    def rel_match_any_occ(_mdf, t, expected):
        occs = find_occ(_mdf, REL_RQ_SIGNALS)
        dbg = []
        for n, g, i in occs:
            sig = get_sig(_mdf, n, g, i)
            if sig is None:
                continue
            raw = get_value_at_time(sig, t)
            tok = get_rel_token(raw)
            short = n.split("::")[-1].split(".")[-1]
            dbg.append(f"{short}={tok or to_text(raw)[:30]}")
            if tok == expected:
                return True, "; ".join(dbg)
        return False, "; ".join(dbg)

    def dedup_keep_order(items):
        seen = set()
        out = []
        for s in items:
            if s not in seen:
                out.append(s)
                seen.add(s)
        return out

    def flag_allows_component(_mdf, t, comp_base_l):
        matched_key = None
        for k in FLAG_MAP.keys():
            if k in comp_base_l:
                matched_key = k
                break
        if not matched_key:
            return True

        flag_names = FLAG_MAP[matched_key]
        any_flag_found = False
        any_flag_one = False

        for fname_flag in flag_names:
            f_occs = find_occ(_mdf, [fname_flag])
            if not f_occs:
                continue
            any_flag_found = True

            for fn, fg, fi in f_occs:
                fsig = get_sig(_mdf, fn, fg, fi)
                if fsig is None:
                    continue
                fv = try_float(get_value_at_time(fsig, t))
                if fv is not None and int(round(fv)) == 1:
                    any_flag_one = True
                    break

            if any_flag_one:
                break

        if any_flag_found:
            return any_flag_one

        return True

    def get_failed_components(_mdf, comp_occs, t, stat_num):
        if stat_num == 22:
            ok, _ = rel_match_any_occ(_mdf, t, "NRQ")
            if not ok:
                return []
            exclude_state = "OPEN"
        elif stat_num == 32:
            ok, _ = rel_match_any_occ(_mdf, t, "RQ")
            if not ok:
                return []
            exclude_state = "CLOSED"
        else:
            return []

        out = []
        for n, g, i in comp_occs:
            base = n.split("::")[-1].split(".")[-1]
            base_l = base.lower()

            sig = get_sig(_mdf, n, g, i)
            if sig is None:
                continue

            state = get_comp_state(get_value_at_time(sig, t))
            if not state:
                continue
            if state == exclude_state:
                continue

            if not flag_allows_component(_mdf, t, base_l):
                continue

            out.append(base_l)

        return dedup_keep_order(out)

    # ============================================================
    # PROCESS (single MF4)
    # ============================================================
    kl_occs = find_occ(mdf, KL30C_SIGNALS)
    ign_occs = find_occ(mdf, IGN_SIGNALS)
    comp_occs = find_occ(mdf, COMP_SIGNALS)

    ign_points = []
    for n, g, i in ign_occs:
        sig = get_sig(mdf, n, g, i)
        if sig:
            ign_points += detect_ign_edges(sig)
    ign_points = sorted(ign_points)

    timing_rows = []
    rca_rows = []

    inf = float("inf")

    for idx, t_on in enumerate(ign_points):
        t_next = ign_points[idx + 1] if idx < len(ign_points) - 1 else inf

        for name, g, i in kl_occs:
            sig = get_sig(mdf, name, g, i)
            if sig is None:
                continue

            trans = get_transitions(sig)

            # ---- Timing ----
            open_start = ""
            open_end = ""
            close_start = ""
            close_end = ""
            t_35 = ""  # first time of stat 35 in this ignition window

            for v, t in trans:
                if not (t_on <= t <= t_next):
                    continue

                if v == 35 and t_35 == "":
                    t_35 = float(t)

                if v == 21 and open_start == "":
                    open_start = float(t)
                if v in (25, 31) and open_start != "" and open_end == "":
                    open_end = float(t)

                if v in (31, 25) and close_start == "":
                    close_start = float(t)
                if v == 35 and close_start != "" and close_end == "":
                    close_end = float(t)

            ign_to_35_time = (t_35 - t_on) if (t_35 != "" and t_on is not None) else ""

            if open_start != "" or open_end != "" or close_start != "" or close_end != "" or t_35 != "":
                span_start = min([x for x in (open_start, close_start) if x != ""] or [t_on])
                span_end_candidates = [x for x in (open_end, close_end) if x != ""]
                span_end = max(span_end_candidates) if span_end_candidates else t_next

                if ign_valid(mdf, ign_occs, span_start, span_end):
                    timing_rows.append({
                        "MF4": fname,
                        "Sw_ID": sw_id,
                        "Sw_version": sw_version,
                        "Open Start": open_start,
                        "Open End": open_end,
                        "Open Time": (open_end - open_start) if (open_start != "" and open_end != "") else "",
                        "Close Start": close_start,
                        "Close End": close_end,
                        "Close Time": (close_end - close_start) if (close_start != "" and close_end != "") else "",
                        "Ign_to_35_Time": ign_to_35_time,
                    })

            # ---- RCA ----
            open_t = open_stat = open_comp = ""
            close_t = close_stat = close_comp = ""
            rel22_dbg = ""
            rel32_dbg = ""

            for v, t in trans:
                if not (t_on <= t <= t_next):
                    continue

                if v in (22, 24):
                    open_t = t
                    open_stat = v
                    if v == 22:
                        ok, rel22_dbg = rel_match_any_occ(mdf, t, "NRQ")
                        open_comp = ", ".join(get_failed_components(mdf, comp_occs, t, 22)) if ok else ""
                    else:
                        open_comp = "EPTO"

                elif v in (32, 34):
                    close_t = t
                    close_stat = v
                    if v == 32:
                        ok, rel32_dbg = rel_match_any_occ(mdf, t, "RQ")
                        close_comp = ", ".join(get_failed_components(mdf, comp_occs, t, 32)) if ok else ""
                    else:
                        close_comp = "EPTO"

            if open_stat or close_stat:
                rca_rows.append({
                    "MF4": fname,
                    "Sw_ID": sw_id,
                    "Sw_version": sw_version,
                    "Open Time": open_t,
                    "Open Stat": open_stat,
                    "Open Component": open_comp,
                    "Close Time": close_t,
                    "Close Stat": close_stat,
                    "Close Component": close_comp,
                    "REL@22(debug)": rel22_dbg,
                    "REL@32(debug)": rel32_dbg,
                })

            break  # keep first KL30C stat signal

    return timing_rows, rca_rows