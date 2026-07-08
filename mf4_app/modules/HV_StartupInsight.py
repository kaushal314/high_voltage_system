def run_hv_startup(mdf, file_name):
    """
    GUI-friendly version of HV_Startup_Sheet1:
    - Input: already-open mdf, file_name
    - Output: rows (list[dict]) for GUI Excel export
    - No glob/main/excel writing
    - No numpy/math
    - SW_ID / Sw_version intentionally NOT included (will add later when you say)
    """
    fname = file_name

    # ============================================================
    # SETTINGS
    # ============================================================
    MERGE_GAP_SEC = 5.0
    VERBOSE = False  # keep False for GUI

    # ============================================================
    # KEYWORDS
    # ============================================================
    IGN_KEYS = ["IgnSwStat"]
    HVIL_KEYS = ["HvilStatNum"]
    KL30_KEYS = ["KL30cStatNum"]
    ISO_KEYS = ["IsoStatNum"]
    HVB_KEYS = ["HVBContStat"]
    BMM_KEYS = ["HbContStat"]
    HVRDY_KEYS = ["HvRdy"]
    PRECHARGE_KEYS = ["PreChrgStatNum"]
    LONGTEST_KEYS = ["FlgLongTest"]
    VEH_SUBVAR_KEYS = ["VehSubVariant"]
    VEH_EPTO_KEYS = ["VehEPTOType"]
    VEH_CLASS_KEYS = ["VehClass"]

    # ============================================================
    # TARGET STATES
    # ============================================================
    HVIL_SUCCESS = 42
    KL30_SUCCESS = 35
    PRECHARGE_COMPLETE = 36

    # ============================================================
    # BASIC HELPERS (no numpy)
    # ============================================================
    def try_float(x):
        try:
            return float(x)
        except:
            return None

    def to_text(val):
        if isinstance(val, (bytes, bytearray)):
            try:
                return val.decode("utf-8", errors="ignore")
            except:
                return str(val)
        return str(val)

    def normalize_text(val):
        txt = to_text(val).upper()
        txt = txt.replace("_", " ").replace("-", " ").replace(".", " ")
        return " ".join(txt.split())

    def best_samples(sig):
        try:
            vals = sig.physical().samples
            if len(vals):
                return vals
        except:
            pass
        return sig.samples

    def normalize_signal_name(name):
        name = str(name).upper()
        if "::" in name:
            name = name.split("::")[-1]
        if "." in name:
            name = name.split(".")[-1]
        return name.replace("_", "")

    def normalize_occurrence(occ):
        return (int(occ[0]), int(occ[1]))

    def find_occ_keyword(_mdf, keywords):
        result = []
        seen = set()
        keys = [normalize_signal_name(k) for k in keywords]

        for channel, occs in _mdf.channels_db.items():
            n_channel = normalize_signal_name(channel)

            matched = False
            for key in keys:
                if key in n_channel:
                    matched = True
                    break
            if not matched:
                continue

            for occ in occs:
                group, index = normalize_occurrence(occ)
                uid = (channel, group, index)
                if uid in seen:
                    continue
                seen.add(uid)
                result.append({"name": channel, "group": group, "index": index})

        return result

    def get_sig(_mdf, occ):
        try:
            return _mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])
        except:
            return None

    def collect_signals(_mdf, keywords):
        signals = []
        for occ in find_occ_keyword(_mdf, keywords):
            sig = get_sig(_mdf, occ)
            if sig is not None:
                signals.append(sig)
        return signals

    def read_constant(_mdf, keywords):
        for occ in find_occ_keyword(_mdf, keywords):
            sig = get_sig(_mdf, occ)
            if sig is None:
                continue
            vals = best_samples(sig)
            if len(vals) == 0:
                continue
            fv = try_float(vals[0])
            if fv is not None:
                return int(round(fv))
            return vals[0]
        return ""

    # ============================================================
    # IGNITION LOGIC
    # ============================================================
    def is_ign_on(val):
        txt = normalize_text(val)
        if "IGN ON" in txt or "IGN_ON" in txt:
            return True
        fv = try_float(val)
        if fv is not None:
            return int(round(fv)) in (2, 3)
        return False

    def detect_ign_edges(sig):
        edges = []
        ts = sig.timestamps
        vs = best_samples(sig)
        if len(vs) < 2:
            return edges

        prev = is_ign_on(vs[0])
        for i in range(1, len(vs)):
            cur = is_ign_on(vs[i])
            if (not prev) and cur:
                edges.append(float(ts[i]))
            prev = cur
        return edges

    def merge_edges(edges, gap):
        out = []
        for t in sorted(edges):
            if (not out) or (t - out[-1]) > gap:
                out.append(t)
        return out

    # manual searchsorted
    def left_index(ts, t0):
        lo, hi = 0, len(ts)
        while lo < hi:
            mid = (lo + hi) // 2
            if ts[mid] < t0:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def right_index(ts, t1):
        lo, hi = 0, len(ts)
        while lo < hi:
            mid = (lo + hi) // 2
            if ts[mid] <= t1:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def first_time_of_value(sig, target, t0, t1):
        ts = sig.timestamps
        vs = best_samples(sig)

        if len(ts) == 0:
            return None

        i0 = left_index(ts, t0)
        i1 = right_index(ts, t1)

        target = int(target)

        for i in range(i0, i1):
            fv = try_float(vs[i])
            if fv is None:
                continue
            if int(round(fv)) == target:
                return float(ts[i])
        return None

    def earliest_value_time(signals, target, t0, t1):
        best = None
        for sig in signals:
            t = first_time_of_value(sig, target, t0, t1)
            if t is None:
                continue
            if best is None or t < best:
                best = t
        return best

    # ============================================================
    # VEHICLE VARIANT
    # ============================================================
    def compute_variant(_mdf):
        sub_variant = read_constant(_mdf, VEH_SUBVAR_KEYS)
        epto = read_constant(_mdf, VEH_EPTO_KEYS)
        veh_class = read_constant(_mdf, VEH_CLASS_KEYS)

        def to_int(x):
            try:
                return int(x)
            except:
                return None

        sv = to_int(sub_variant)
        vc = to_int(veh_class)

        if sv in (0, 3):
            return "Gen3 Mercedes", epto
        if sv == 1:
            if vc == 70:
                return "BEV LH", epto
            if vc == 71:
                return "Fuel Cell", epto
            if vc == 63:
                return "eIntouro", epto
            return "Gen3 DB", epto

        return str(sub_variant), epto

    # ============================================================
    # LONG TEST
    # ============================================================
    def is_long_test_present(signals, t0, t1):
        for sig in signals:
            ts = sig.timestamps
            vs = best_samples(sig)
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)
            for i in range(i0, i1):
                fv = try_float(vs[i])
                if fv is not None and int(round(fv)) == 1:
                    return True
        return False

    # ============================================================
    # ISO LOGIC (31 then 40/41)
    # ============================================================
    def get_iso_result(iso_signals, t0, t1):
        best_31 = None
        best_end = None

        for sig in iso_signals:
            ts = sig.timestamps
            vs = best_samples(sig)
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)

            iso31_t = None
            iso_end_t = None

            for i in range(i0, i1):
                fv = try_float(vs[i])
                if fv is None:
                    continue
                state = int(round(fv))

                if state == 31 and iso31_t is None:
                    iso31_t = float(ts[i])
                elif iso31_t is not None and state in (40, 41):
                    iso_end_t = float(ts[i])
                    break

            if iso31_t is not None and iso_end_t is not None:
                if best_31 is None or iso31_t < best_31:
                    best_31 = iso31_t
                    best_end = iso_end_t

        return best_31, best_end

    # ============================================================
    # PRECHARGE STAGE-1 (31/32 -> 100)
    # ============================================================
    def get_precharge_stage1_time(precharge_signals, t0, t1):
        best = None
        for sig in precharge_signals:
            ts = sig.timestamps
            vs = best_samples(sig)

            start_t = None
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)

            for i in range(i0, i1):
                fv = try_float(vs[i])
                if fv is None:
                    continue
                state = int(round(fv))

                if state in (31, 32) and start_t is None:
                    start_t = float(ts[i])
                elif state == 100 and start_t is not None:
                    dt = float(ts[i]) - start_t
                    if best is None:
                        best = dt
                    break
        return best

    def get_precharge_complete_time(precharge_signals, t0, t1):
        return earliest_value_time(precharge_signals, PRECHARGE_COMPLETE, t0, t1)

    # ============================================================
    # BMM/HVB/HVRDY READY HELPERS
    # ============================================================
    def get_bmm_ready_time(bmm_signals, t0, t1):
        best = None
        for sig in bmm_signals:
            ts = sig.timestamps
            vs = best_samples(sig)
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)

            for i in range(i0, i1):
                txt = normalize_text(vs[i])
                if ("CONTACTOR" in txt) and ("CLOSED" in txt):
                    cur = float(ts[i])
                    if best is None or cur < best:
                        best = cur
                    break

                fv = try_float(vs[i])
                if fv is not None and int(round(fv)) == 2:
                    cur = float(ts[i])
                    if best is None or cur < best:
                        best = cur
                    break
        return best

    def get_hvb_ready_time(hvb_signals, t0, t1):
        best = None
        for sig in hvb_signals:
            ts = sig.timestamps
            vs = best_samples(sig)
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)

            for i in range(i0, i1):
                txt = normalize_text(vs[i])
                if ("CTRS ON" in txt) or ("CTRS_ON" in txt):
                    cur = float(ts[i])
                    if best is None or cur < best:
                        best = cur
                    break
        return best

    def get_hvrdy_ready_time(hvrdy_signals, t0, t1):
        best = None
        for sig in hvrdy_signals:
            ts = sig.timestamps
            vs = best_samples(sig)
            i0 = left_index(ts, t0)
            i1 = right_index(ts, t1)

            for i in range(i0, i1):
                txt = normalize_text(vs[i])
                if ("RDY" in txt) and ("NRDY" not in txt):
                    cur = float(ts[i])
                    if best is None or cur < best:
                        best = cur
                    break

                fv = try_float(vs[i])
                if fv is not None and int(round(fv)) == 1:
                    cur = float(ts[i])
                    if best is None or cur < best:
                        best = cur
                    break
        return best

    def detect_hv_ready(hvb_signals, bmm_signals, hvrdy_signals, precharge_signals, t0, t1):
        t_hvb = get_hvb_ready_time(hvb_signals, t0, t1)
        if t_hvb is not None:
            return t_hvb, "HVB_CONT:CTRS_ON"

        t_bmm = get_bmm_ready_time(bmm_signals, t0, t1)
        if t_bmm is not None:
            return t_bmm, "BMM: ALL CONTACTORS CLOSED"

        t_hvr = get_hvrdy_ready_time(hvrdy_signals, t0, t1)
        if t_hvr is not None:
            return t_hvr, "HVRDY:RDY"

        t_pre = get_precharge_complete_time(precharge_signals, t0, t1)
        if t_pre is not None:
            return t_pre, "PRECHARGE_COMPLETE:36"

        return None, ""

    # ============================================================
    # BUILD SIGNAL GROUPS
    # ============================================================
    def build_signal_groups(_mdf):
        return {
            "ign": collect_signals(_mdf, IGN_KEYS),
            "hvil": collect_signals(_mdf, HVIL_KEYS),
            "kl30": collect_signals(_mdf, KL30_KEYS),
            "iso": collect_signals(_mdf, ISO_KEYS),
            "hvb": collect_signals(_mdf, HVB_KEYS),
            "bmm": collect_signals(_mdf, BMM_KEYS),
            "hvrdy": collect_signals(_mdf, HVRDY_KEYS),
            "precharge": collect_signals(_mdf, PRECHARGE_KEYS),
            "longtest": collect_signals(_mdf, LONGTEST_KEYS),
        }

    # ============================================================
    # PROCESS (mdf already open)
    # ============================================================
    rows = []

    variant, epto = compute_variant(mdf)
    groups = build_signal_groups(mdf)

    ign_edges = []
    for sig in groups["ign"]:
        ign_edges.extend(detect_ign_edges(sig))

    ign_points = merge_edges(ign_edges, MERGE_GAP_SEC)
    if not ign_points:
        return []

    inf = float("inf")

    for idx, ign_t in enumerate(ign_points):
        cycle_num = idx + 1
        win_end = ign_points[idx + 1] if idx < len(ign_points) - 1 else inf

        hvil_t = earliest_value_time(groups["hvil"], HVIL_SUCCESS, ign_t, win_end)
        if hvil_t is None:
            continue

        kl30_t = earliest_value_time(groups["kl30"], KL30_SUCCESS, hvil_t, win_end)
        if kl30_t is None:
            continue

        iso31_t, iso_end_t = get_iso_result(groups["iso"], kl30_t, win_end)
        if iso31_t is None or iso_end_t is None:
            continue

        hv_ready_t, hv_ref = detect_hv_ready(
            groups["hvb"], groups["bmm"], groups["hvrdy"], groups["precharge"], iso_end_t, win_end
        )
        if hv_ready_t is None:
            continue

        if not (ign_t <= hvil_t <= kl30_t <= iso31_t <= iso_end_t <= hv_ready_t):
            continue

        dt_hv_ready = hv_ready_t - ign_t
        dt_hvil = hvil_t - ign_t
        dt_kl30 = kl30_t - ign_t
        dt_iso = iso_end_t - iso31_t

        pre_stage1 = get_precharge_stage1_time(groups["precharge"], ign_t, win_end)
        pre_complete_t = get_precharge_complete_time(groups["precharge"], ign_t, win_end)
        dt_pre_complete = (pre_complete_t - ign_t) if pre_complete_t is not None else ""

        long_test = "YES" if is_long_test_present(groups["longtest"], ign_t, win_end) else "NO"

        if epto == "":
            epto_available = ""
        else:
            try:
                epto_available = "YES" if int(epto) != 0 else "NO"
            except:
                epto_available = "YES"

        if VERBOSE:
            print(f"{fname} Cycle {cycle_num} IGN={ign_t:.3f} HV_READY={hv_ready_t:.3f} REF={hv_ref}")

        rows.append({
            "MF4 Name": fname,
            "Veh_Variant": variant,
            "Epto Available?": epto_available,
            "dt HV_Ready ( Ignition on -- HV Ready)": dt_hv_ready,
            "dt HVIL Closure": dt_hvil,
            "dt Kl30c Success": dt_kl30,
            "dt Isolation Check": dt_iso,
            "dt Precharge stage 1": pre_stage1 if pre_stage1 is not None else "",
            "dt Precharge complete": dt_pre_complete,
            "Long test triggered?": long_test,
            "Cycle num": cycle_num,
            "HV Ready Reference": hv_ref,
        })

    return rows