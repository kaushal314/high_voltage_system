#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import glob
import math
import numpy as np
import pandas as pd

from asammdf import MDF


# ============================================================
# USER SETTINGS
# ============================================================

MF4_FOLDER = r"C:\Users\KAUSKUM\Music\hvst"

OUTPUT_FILE = os.path.join(
    MF4_FOLDER,
    "HV_Startup_Sheet1.xlsx"
)

MERGE_GAP_SEC = 5.0

EPS = 1e-9

VERBOSE = True


# ============================================================
# KEYWORDS
# ============================================================

IGN_KEYS = [
    "IgnSwStat"
]

HVIL_KEYS = [
    "HvilStatNum"
]

KL30_KEYS = [
    "KL30cStatNum"
]

ISO_KEYS = [
    "IsoStatNum"
]

HVB_KEYS = [
    "HVBContStat"
]

BMM_KEYS = [
    "HbContStat"
]

HVRDY_KEYS = [
    "HvRdy"
]

PRECHARGE_KEYS = [
    "PreChrgStatNum"
]

LONGTEST_KEYS = [
    "FlgLongTest"
]

VEH_SUBVAR_KEYS = [
    "VehSubVariant"
]

VEH_EPTO_KEYS = [
    "VehEPTOType"
]

VEH_CLASS_KEYS = [
    "VehClass"
]


# ============================================================
# TARGET STATES
# ============================================================

HVIL_SUCCESS = 42

KL30_SUCCESS = 35

ISO_START = 31

ISO_ENDS = [40, 41]

PRECHARGE_COMPLETE = 36


# ============================================================
# BASIC HELPERS
# ============================================================

def try_float(x):

    try:
        return float(x)

    except:
        return None


def to_text(val):

    if isinstance(val, (bytes, bytearray)):

        try:
            return val.decode(
                "utf-8",
                errors="ignore"
            )

        except:
            return str(val)

    return str(val)


def normalize_text(val):

    txt = to_text(val).upper()

    txt = txt.replace("_", " ")
    txt = txt.replace("-", " ")
    txt = txt.replace(".", " ")

    txt = " ".join(txt.split())

    return txt


def best_samples(sig):

    try:

        vals = sig.physical().samples

        if len(vals):
            return vals

    except:
        pass

    return sig.samples


# ============================================================
# SIGNAL NAME NORMALIZATION
# ============================================================

def normalize_signal_name(name):

    name = str(name).upper()

    if "::" in name:
        name = name.split("::")[-1]

    if "." in name:
        name = name.split(".")[-1]

    name = name.replace("_", "")

    return name


# ============================================================
# OCCURRENCE HELPER
# ============================================================

def normalize_occurrence(occ):

    return (
        int(occ[0]),
        int(occ[1])
    )


# ============================================================
# KL30 SCRIPT STYLE SIGNAL SEARCH
# ============================================================

def find_occ_keyword(
    mdf,
    keywords
):

    result = []

    seen = set()

    keys = [

        normalize_signal_name(k)

        for k in keywords
    ]

    for channel, occs in mdf.channels_db.items():

        n_channel = normalize_signal_name(
            channel
        )

        matched = False

        for key in keys:

            if key in n_channel:

                matched = True
                break

        if not matched:
            continue

        for occ in occs:

            group, index = normalize_occurrence(
                occ
            )

            unique_id = (
                channel,
                group,
                index
            )

            if unique_id in seen:
                continue

            seen.add(unique_id)

            result.append({
                "name": channel,
                "group": group,
                "index": index
            })

    return result


# ============================================================
# GET SIGNAL
# ============================================================

def get_sig(
    mdf,
    occ
):

    try:

        return mdf.get(
            name=occ["name"],
            group=occ["group"],
            index=occ["index"]
        )

    except:

        return None


# ============================================================
# COLLECT SIGNALS
# ============================================================

def collect_signals(
    mdf,
    keywords
):

    signals = []

    occs = find_occ_keyword(
        mdf,
        keywords
    )

    for occ in occs:

        sig = get_sig(
            mdf,
            occ
        )

        if sig is not None:

            signals.append(sig)

    return signals


# ============================================================
# READ CONSTANT SIGNAL
# ============================================================

def read_constant(
    mdf,
    keywords
):

    occs = find_occ_keyword(
        mdf,
        keywords
    )

    for occ in occs:

        sig = get_sig(
            mdf,
            occ
        )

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

    #
    # ENUM VALUES
    #
    # I_C04_IGNSW_STAT_IGN_ON
    #

    if "IGN ON" in txt:
        return True

    if "IGN_ON" in txt:
        return True

    #
    # NUMERIC VALUES
    #

    fv = try_float(val)

    if fv is not None:

        return int(round(fv)) in [
            2,
            3
        ]

    return False


# ============================================================
# IGNITION EDGE DETECTION
# OFF -> ON
# ============================================================

def detect_ign_edges(sig):

    edges = []

    ts = np.array(
        sig.timestamps,
        copy=True
    )

    vs = np.array(
        best_samples(sig),
        copy=True
    )

    if len(vs) < 2:
        return edges

    prev = is_ign_on(vs[0])

    for i in range(
        1,
        len(vs)
    ):

        cur = is_ign_on(
            vs[i]
        )

        if (
            not prev
            and
            cur
        ):

            edges.append(
                float(ts[i])
            )

        prev = cur

    return edges


# ============================================================
# MERGE CLOSE IGN EVENTS
# ============================================================

def merge_edges(
    edges,
    gap=5.0
):

    out = []

    for t in sorted(edges):

        if (
            not out
            or
            (t - out[-1]) > gap
        ):
            out.append(t)

    return out


# ============================================================
# VALUE SEARCH
# ============================================================

def first_time_of_value(
    sig,
    target,
    t0,
    t1
):

    ts = np.array(
        sig.timestamps,
        copy=True
    )

    vs = np.array(
        best_samples(sig),
        copy=True
    )

    i0 = int(
        np.searchsorted(
            ts,
            t0,
            "left"
        )
    )

    i1 = int(
        np.searchsorted(
            ts,
            t1,
            "right"
        )
    )

    target = int(target)

    for i in range(i0, i1):

        fv = try_float(vs[i])

        if fv is None:
            continue

        if int(round(fv)) == target:

            return float(ts[i])

    return None


# ============================================================
# EARLIEST VALUE ACROSS ALL SIGNALS
# ============================================================

def earliest_value_time(
    signals,
    target,
    t0,
    t1
):

    best = None

    for sig in signals:

        t = first_time_of_value(
            sig,
            target,
            t0,
            t1
        )

        if t is None:
            continue

        if (
            best is None
            or
            t < best
        ):
            best = t

    return best

# ============================================================
# VEHICLE VARIANT
# ============================================================

def compute_variant(mdf):

    sub_variant = read_constant(
        mdf,
        VEH_SUBVAR_KEYS
    )

    epto = read_constant(
        mdf,
        VEH_EPTO_KEYS
    )

    veh_class = read_constant(
        mdf,
        VEH_CLASS_KEYS
    )

    def to_int(x):
        try:
            return int(x)
        except:
            return None

    sv = to_int(sub_variant)
    vc = to_int(veh_class)

    if sv in [0, 3]:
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

def is_long_test_present(
    signals,
    t0,
    t1
):

    for sig in signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        for i in range(i0, i1):

            fv = try_float(vs[i])

            if (
                fv is not None
                and
                int(round(fv)) == 1
            ):
                return True

    return False


# ============================================================
# ISO LOGIC
#
# ISO = 31
#      ↓
# ISO = 40 / 41
# ============================================================

def get_iso_result(
    iso_signals,
    t0,
    t1
):

    best_31 = None
    best_end = None

    for sig in iso_signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        iso31_t = None
        iso_end_t = None

        for i in range(i0, i1):

            fv = try_float(vs[i])

            if fv is None:
                continue

            state = int(round(fv))

            if (
                state == 31
                and
                iso31_t is None
            ):
                iso31_t = float(ts[i])

            elif (
                iso31_t is not None
                and
                state in [40, 41]
            ):
                iso_end_t = float(ts[i])
                break

        if (
            iso31_t is not None
            and
            iso_end_t is not None
        ):

            if (
                best_31 is None
                or
                iso31_t < best_31
            ):
                best_31 = iso31_t
                best_end = iso_end_t

    return (
        best_31,
        best_end
    )


# ============================================================
# PRECHARGE STAGE-1
#
# 31 / 32 -> 100
# ============================================================

def get_precharge_stage1_time(
    precharge_signals,
    t0,
    t1
):

    best = None

    for sig in precharge_signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        start_t = None

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        for i in range(i0, i1):

            fv = try_float(vs[i])

            if fv is None:
                continue

            state = int(round(fv))

            if (
                state in [31, 32]
                and
                start_t is None
            ):
                start_t = float(ts[i])

            elif (
                state == 100
                and
                start_t is not None
            ):
                dt = float(ts[i]) - start_t

                if best is None:
                    best = dt

                break

    return best


# ============================================================
# PRECHARGE COMPLETE
#
# STATE = 36
# ============================================================

def get_precharge_complete_time(
    precharge_signals,
    t0,
    t1
):

    return earliest_value_time(
        precharge_signals,
        PRECHARGE_COMPLETE,
        t0,
        t1
    )


# ============================================================
# BMM CONTACTOR CLOSED
# ============================================================

def get_bmm_ready_time(
    bmm_signals,
    t0,
    t1
):

    best = None

    for sig in bmm_signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        for i in range(i0, i1):

            txt = normalize_text(vs[i])

            if (
                "CONTACTOR" in txt
                and
                "CLOSED" in txt
            ):

                cur = float(ts[i])

                if best is None or cur < best:
                    best = cur

                break

            fv = try_float(vs[i])

            if (
                fv is not None
                and
                int(round(fv)) == 2
            ):

                cur = float(ts[i])

                if best is None or cur < best:
                    best = cur

                break

    return best


# ============================================================
# HVB READY
#
# CTRS_ON
# ============================================================

def get_hvb_ready_time(
    hvb_signals,
    t0,
    t1
):

    best = None

    for sig in hvb_signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        for i in range(i0, i1):

            txt = normalize_text(vs[i])

            if (
                "CTRS ON" in txt
                or
                "CTRS_ON" in txt
            ):

                cur = float(ts[i])

                if best is None or cur < best:
                    best = cur

                break

    return best


# ============================================================
# HVRDY READY
#
# RDY
# ============================================================

def get_hvrdy_ready_time(
    hvrdy_signals,
    t0,
    t1
):

    best = None

    for sig in hvrdy_signals:

        ts = np.array(sig.timestamps, copy=True)
        vs = np.array(best_samples(sig), copy=True)

        i0 = int(np.searchsorted(ts, t0, "left"))
        i1 = int(np.searchsorted(ts, t1, "right"))

        for i in range(i0, i1):

            txt = normalize_text(vs[i])

            if (
                "RDY" in txt
                and
                "NRDY" not in txt
            ):

                cur = float(ts[i])

                if best is None or cur < best:
                    best = cur

                break

            fv = try_float(vs[i])

            if (
                fv is not None
                and
                int(round(fv)) == 1
            ):

                cur = float(ts[i])

                if best is None or cur < best:
                    best = cur

                break

    return best


# ============================================================
# FINAL HV READY
#
# PRIORITY
# HVB
# BMM
# HVRDY
# PRECHARGE
# ============================================================

def detect_hv_ready(
    hvb_signals,
    bmm_signals,
    hvrdy_signals,
    precharge_signals,
    t0,
    t1
):

    t_hvb = get_hvb_ready_time(
        hvb_signals,
        t0,
        t1
    )

    if t_hvb is not None:

        return (
            t_hvb,
            "HVB_CONT:CTRS_ON"
        )

    t_bmm = get_bmm_ready_time(
        bmm_signals,
        t0,
        t1
    )

    if t_bmm is not None:

        return (
            t_bmm,
            "BMM: ALL CONTACTORS CLOSED"
        )

    t_hvr = get_hvrdy_ready_time(
        hvrdy_signals,
        t0,
        t1
    )

    if t_hvr is not None:

        return (
            t_hvr,
            "HVRDY:RDY"
        )

    t_pre = get_precharge_complete_time(
        precharge_signals,
        t0,
        t1
    )

    if t_pre is not None:

        return (
            t_pre,
            "PRECHARGE_COMPLETE:36"
        )

    return (
        None,
        ""
    )


# ============================================================
# BUILD SIGNAL GROUPS
# ============================================================

def build_signal_groups(mdf):

    return {

        "ign":
            collect_signals(
                mdf,
                IGN_KEYS
            ),

        "hvil":
            collect_signals(
                mdf,
                HVIL_KEYS
            ),

        "kl30":
            collect_signals(
                mdf,
                KL30_KEYS
            ),

        "iso":
            collect_signals(
                mdf,
                ISO_KEYS
            ),

        "hvb":
            collect_signals(
                mdf,
                HVB_KEYS
            ),

        "bmm":
            collect_signals(
                mdf,
                BMM_KEYS
            ),

        "hvrdy":
            collect_signals(
                mdf,
                HVRDY_KEYS
            ),

        "precharge":
            collect_signals(
                mdf,
                PRECHARGE_KEYS
            ),

        "longtest":
            collect_signals(
                mdf,
                LONGTEST_KEYS
            ),
    }

# ============================================================
# PROCESS SINGLE MF4
# ============================================================

def process_file(path):

    fname = os.path.basename(path)

    print(f"\nProcessing : {fname}")

    try:

        mdf = MDF(path)

    except Exception as e:

        print("Open Failed :", e)

        return []

    rows = []

    # =======================================================
    # VARIANT
    # =======================================================

    variant, epto = compute_variant(
        mdf
    )

    # =======================================================
    # SIGNAL GROUPS
    # =======================================================

    groups = build_signal_groups(
        mdf
    )

    ign_signals = groups["ign"]

    hvil_signals = groups["hvil"]

    kl30_signals = groups["kl30"]

    iso_signals = groups["iso"]

    hvb_signals = groups["hvb"]

    bmm_signals = groups["bmm"]

    hvrdy_signals = groups["hvrdy"]

    precharge_signals = groups["precharge"]

    longtest_signals = groups["longtest"]

    # =======================================================
    # IGNITION STARTS
    # =======================================================

    ign_edges = []

    for sig in ign_signals:

        ign_edges.extend(
            detect_ign_edges(sig)
        )

    ign_points = merge_edges(
        ign_edges,
        MERGE_GAP_SEC
    )

    # =======================================================
    # FALLBACK
    # =======================================================

    if not ign_points:

        print("No IGN edges found")

        mdf.close()

        return []

    # =======================================================
    # PROCESS EACH IGNITION CYCLE
    # =======================================================

    for idx, ign_t in enumerate(
        ign_points
    ):

        cycle_num = idx + 1

        # ---------------------------------------------------
        # STARTUP WINDOW
        # ---------------------------------------------------

        if idx < len(ign_points) - 1:

            win_end = ign_points[idx + 1]

        else:

            win_end = float("inf")

        # ---------------------------------------------------
        # STEP 1
        # HVIL = 42
        # ---------------------------------------------------

        hvil_t = earliest_value_time(

            hvil_signals,

            HVIL_SUCCESS,

            ign_t,

            win_end

        )

        if hvil_t is None:

            continue

        # ---------------------------------------------------
        # STEP 2
        # KL30 = 35
        # ---------------------------------------------------

        kl30_t = earliest_value_time(

            kl30_signals,

            KL30_SUCCESS,

            hvil_t,

            win_end

        )

        if kl30_t is None:

            continue

        # ---------------------------------------------------
        # STEP 3
        # ISO 31 -> 40/41
        # ---------------------------------------------------

        iso31_t, iso_end_t = get_iso_result(

            iso_signals,

            kl30_t,

            win_end

        )

        if iso31_t is None:

            continue

        if iso_end_t is None:

            continue

        # ---------------------------------------------------
        # STEP 4
        # HV READY
        # ---------------------------------------------------

        hv_ready_t, hv_ref = detect_hv_ready(

            hvb_signals,

            bmm_signals,

            hvrdy_signals,

            precharge_signals,

            iso_end_t,

            win_end

        )

        if hv_ready_t is None:

            continue

        # ---------------------------------------------------
        # VALIDATION
        # ---------------------------------------------------

        if not (

            ign_t <= hvil_t <= kl30_t <= iso31_t <= iso_end_t <= hv_ready_t

        ):

            continue

        # ---------------------------------------------------
        # TIMINGS
        # ---------------------------------------------------

        dt_hv_ready = (

            hv_ready_t - ign_t

        )

        dt_hvil = (

            hvil_t - ign_t

        )

        dt_kl30 = (

            kl30_t - ign_t

        )

        dt_iso = (

            iso_end_t - iso31_t

        )

        # ---------------------------------------------------
        # PRECHARGE
        # ---------------------------------------------------

        pre_stage1 = get_precharge_stage1_time(

            precharge_signals,

            ign_t,

            win_end

        )

        pre_complete_t = get_precharge_complete_time(

            precharge_signals,

            ign_t,

            win_end

        )

        if pre_complete_t is not None:

            dt_pre_complete = (

                pre_complete_t - ign_t

            )

        else:

            dt_pre_complete = ""

        # ---------------------------------------------------
        # LONG TEST
        # ---------------------------------------------------

        long_test = (

            "YES"

            if is_long_test_present(

                longtest_signals,

                ign_t,

                win_end

            )

            else

            "NO"

        )

        # ---------------------------------------------------
        # EPTO
        # ---------------------------------------------------

        if epto == "":

            epto_available = ""

        else:

            try:

                epto_available = (

                    "YES"

                    if int(epto) != 0

                    else "NO"

                )

            except:

                epto_available = "YES"

        # ---------------------------------------------------
        # DEBUG
        # ---------------------------------------------------

        if VERBOSE:

            print(
                f"\nCycle {cycle_num}"
            )

            print(
                f"IGN      : {ign_t:.3f}"
            )

            print(
                f"HVIL42   : {hvil_t:.3f}"
            )

            print(
                f"KL3035   : {kl30_t:.3f}"
            )

            print(
                f"ISO31    : {iso31_t:.3f}"
            )

            print(
                f"ISO40/41 : {iso_end_t:.3f}"
            )

            print(
                f"HV READY : {hv_ready_t:.3f}"
            )

            print(
                f"REF      : {hv_ref}"
            )

        # ---------------------------------------------------
        # OUTPUT ROW
        # ---------------------------------------------------

        rows.append({

            "MF4 Name":
                fname,

            "Veh_Variant":
                variant,

            "Epto Available?":
                epto_available,

            "dt HV_Ready ( Ignition on -- HV Ready)":
                dt_hv_ready,

            "dt HVIL Closure":
                dt_hvil,

            "dt Kl30c Success":
                dt_kl30,

            "dt Isolation Check":
                dt_iso,

            "dt Precharge stage 1":
                pre_stage1
                if pre_stage1 is not None
                else "",

            "dt Precharge complete":
                dt_pre_complete,

            "Long test triggered?":
                long_test,

            "Cycle num":
                cycle_num,

            "HV Ready Reference":
                hv_ref,

        })

    mdf.close()

    return rows

# ============================================================
# WRITE EXCEL
# ============================================================

def write_excel(rows):

    columns = [

        "MF4 Name",

        "Veh_Variant",

        "Epto Available?",

        "dt HV_Ready ( Ignition on -- HV Ready)",

        "dt HVIL Closure",

        "dt Kl30c Success",

        "dt Isolation Check",

        "dt Precharge stage 1",

        "dt Precharge complete",

        "Long test triggered?",

        "Cycle num",

        "HV Ready Reference",
    ]

    df = pd.DataFrame(
        rows,
        columns=columns
    )

    with pd.ExcelWriter(
        OUTPUT_FILE,
        engine="openpyxl"
    ) as writer:

        df.to_excel(
            writer,
            sheet_name="HV_Startup_Sheet1",
            index=False
        )

    print("\n=================================")
    print("Excel Saved")
    print("Rows :", len(df))
    print("File :", OUTPUT_FILE)
    print("=================================")


# ============================================================
# GET MF4 FILES
# ============================================================

def get_mf4_files(folder):

    mf4_files = []

    mf4_files.extend(
        glob.glob(
            os.path.join(
                folder,
                "*.mf4"
            )
        )
    )

    mf4_files.extend(
        glob.glob(
            os.path.join(
                folder,
                "*.MF4"
            )
        )
    )

    return sorted(
        list(set(mf4_files))
    )


# ============================================================
# MAIN
# ============================================================

def main():

    files = get_mf4_files(
        MF4_FOLDER
    )

    print(
        f"\nFound {len(files)} MF4 files"
    )

    all_rows = []

    for idx, file_path in enumerate(
        files,
        start=1
    ):

        print(
            f"\n[{idx}/{len(files)}] "
            f"{os.path.basename(file_path)}"
        )

        rows = process_file(
            file_path
        )

        all_rows.extend(
            rows
        )

    write_excel(
        all_rows
    )

    print("\nDONE")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    main()
