#!/usr/bin/env python3
# -*- coding: utf-8 -*-
 
import os
import glob
import numpy as np
import pandas as pd
from asammdf import MDF
 
# ============================================================
# CONFIG
# ============================================================
 
MF4_FOLDER = r"C:\1.Innovation\MF4\Gen3\V159_22_01_2026\UseCase1"
OUTPUT_FILE = os.path.join(MF4_FOLDER, "HVIL_Analysis.xlsx")
 
MF4_PATTERNS = ["*.mf4", "*.MF4"]
 
FAULT_WINDOW_AFTER = 1.0  # seconds (only AFTER as per your confirmation)
 
IGN_BASE = "IgnSw_Stat_SCA"
HVIL_STATE_NUM = "HVS_HvilStatNum_CPC6"
HVIL_FAULT = "hvs_m_FlgHVILFault"
 
# ---------------- COMPONENT MAPPING ---------------- #
 
HVIL_GROUPS = [
    {"name": "DCCB1 Loop1", "arvmm": "HVIL_Loop1_Stat_DCCB1",
     "iface": "pmc2_g_IfaceDccb1Loop1HvilStat_u2",
     "local": "dccb1_i_Loop1HvilStat_u2"},
    {"name": "DCCB1 Loop2", "arvmm": "HVIL_Loop2_Stat_DCCB1",
     "iface": "pmc2_g_IfaceDccb1Loop2HvilStat_u2",
     "local": "dccb1_i_Loop2HvilStat_u2"},
    {"name": "DCCB1 Loop3", "arvmm": "HVIL_Loop3_Stat_DCCB1",
     "iface": "pmc2_g_IfaceDccb1Loop3HvilStat_u2",
     "local": "dccb1_i_Loop3HvilStat_u2"},
 
    {"name": "BMM", "arvmm": "HVB_HVIL_Stat",
     "iface": "pmc2_g_IfaceBmmHvilStat_u2",
     "local": "bmm_i_HvilStat_u2"},
 
    {"name": "PTIce1", "arvmm": "HVIL_Stat_PTIce1",
     "iface": "pmc2_g_IfacePtice1HVILStat_u2",
     "local": "ptice1_i_HvilStat_u2"},
 
    {"name": "PTIce2", "arvmm": "HVIL_Stat_PTIce2",
     "iface": "pmc2_g_IfacePtice2HVILStat_u2",
     "local": "ptice2_i_HvilStat_u2"},
]
 
# ============================================================
# HELPERS
# ============================================================
 
def norm(v):
    if isinstance(v, (bytes, bytearray)):
        try:
            v = v.decode()
        except:
            pass
    return str(v).strip().upper()
 
def to_float(v):
    try:
        return float(v)
    except:
        return None
 
def best_samples(sig):
    try:
        return sig.physical().samples
    except:
        return sig.samples
 
def collect(mdf, base):
    out = []
    for full, occs in mdf.channels_db.items():
        if full.split(".")[-1] == base:
            for g, i in occs:
                out.append({"name": full, "group": g, "index": i})
    return out
 
def get_sig(mdf, occ):
    return mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])
 
# ---------------- IGNITION ---------------- #
 
def ign_on(v):
    s = norm(v)
    return s in {"IGN_ON", "ON", "CRANK"}
 
def ign_off(v):
    s = norm(v)
    return s in {"OFF", "ACC", "SNA"}
 
# get value at time (nearest BEFORE)
def val_at(sig, t):
    ts = sig.timestamps
    vs = best_samples(sig)
    if len(ts) == 0:
        return None
    idx = np.searchsorted(ts, t) - 1
    idx = max(0, idx)
    return vs[idx]
 
# ============================================================
# SHEET 1
# ============================================================
 
def extract_cycles(sig):
    t = sig.timestamps
    v = best_samples(sig)
 
    cycles = []
    active = False
 
    for i in range(1, len(v)):
        prev = norm(v[i-1])
        curr = norm(v[i])
 
        # start cycle
        if (not active) and ign_on(curr) and ign_off(prev):
            start = t[i]
            active = True
 
        # end cycle
        elif active and ign_off(curr):
            end = t[i]
            cycles.append((start, end))
            active = False
 
    return cycles
 
def sheet1_logic(mdf, fname):
    out = []
 
    ign_occ = collect(mdf, IGN_BASE)
    if not ign_occ:
        return out
 
    ign_sig = get_sig(mdf, ign_occ[0])
    cycles = extract_cycles(ign_sig)
 
    hvil_occ = collect(mdf, HVIL_STATE_NUM)
 
    if not hvil_occ:
        for i, (t_on, t_off) in enumerate(cycles, 1):
            out.append({
                "MF4 Name": fname,
                "Cycle": i,
                "Ign ON": t_on,
                "Ign OFF": t_off,
                "HVIL 42 Time": "Signal Missing",
                "dt": "",
                "Status": "STATE SIGNAL MISSING"
            })
        return out
 
    sig = get_sig(mdf, hvil_occ[0])
    ts = sig.timestamps
    vs = best_samples(sig)
 
    for i, (t_on, t_off) in enumerate(cycles, 1):
        t42 = None
 
        for j in range(len(vs)):
            if t_on <= ts[j] <= t_off:
                fv = to_float(vs[j])
                if fv is not None and int(round(fv)) == 42:
                    t42 = ts[j]
                    break
 
        if t42:
            out.append({
                "MF4 Name": fname,
                "Cycle": i,
                "Ign ON": t_on,
                "Ign OFF": t_off,
                "HVIL 42 Time": t42,
                "dt": t42 - t_on,
                "Status": "PASS"
            })
        else:
            out.append({
                "MF4 Name": fname,
                "Cycle": i,
                "Ign ON": t_on,
                "Ign OFF": t_off,
                "HVIL 42 Time": "",
                "dt": t_off - t_on,
                "Status": "FAIL"
            })
 
    return out
 
# ============================================================
# SHEET 2
# ============================================================
 
def parse_arvmm(v):
    s = norm(v)
    last = s.split("_")[-1]
    return last
 
def is_closed_numeric(v):
    fv = to_float(v)
    return fv is not None and int(round(fv)) == 1
 
def compute_status(val, sig_type, hvil_fault_active):
    if val is None:
        return "UNKNOWN", False
 
    if sig_type == "ARVMM":
        state = parse_arvmm(val)
        if state == "CLOSED":
            return state, True
        elif state == "SNA":
            return state, False  # already under fault → treat fail
        else:
            return state, False
    else:
        if is_closed_numeric(val):
            return "CLOSED", True
        else:
            return "NOT_CLOSED", False
 
def eval_group(mdf, grp, t_fail):
    # priority: ARVMM -> IFACE -> LOCAL
 
    # ---------- ARVMM ----------
    for occ in collect(mdf, grp["arvmm"]):
        sig = get_sig(mdf, occ)
        val = val_at(sig, t_fail)
        if val is not None:
            parsed = parse_arvmm(val)
            if parsed == "SNA":
                break  # fallback
            return ("ARVMM", occ["name"], val)
 
    # ---------- IFACE ----------
    for occ in collect(mdf, grp["iface"]):
        sig = get_sig(mdf, occ)
        val = val_at(sig, t_fail)
        if val is not None:
            return ("IFACE", occ["name"], val)
 
    # ---------- LOCAL ----------
    for occ in collect(mdf, grp["local"]):
        sig = get_sig(mdf, occ)
        val = val_at(sig, t_fail)
        if val is not None:
            return ("LOCAL", occ["name"], val)
 
    return None
 
def sheet2_logic(mdf, fname):
    out = []
 
    ign_occ = collect(mdf, IGN_BASE)
    fault_occ = collect(mdf, HVIL_FAULT)
 
    if not ign_occ or not fault_occ:
        return out
 
    ign_sig = get_sig(mdf, ign_occ[0])
    fault_sig = get_sig(mdf, fault_occ[0])
 
    tf = fault_sig.timestamps
    vf = best_samples(fault_sig)
 
    logged = set()
 
    prev = 0
    for i in range(len(vf)):
        fv = to_float(vf[i])
        if fv is None:
            continue
 
        cur = int(round(fv))
 
        # rising edge
        if prev == 0 and cur == 1:
            t_fail = tf[i]
 
            # ignition ON
            if not ign_on(val_at(ign_sig, t_fail)):
                continue
 
            culprits = []
 
            # apply +1 sec window
            t_eval = t_fail + FAULT_WINDOW_AFTER
 
            for grp in HVIL_GROUPS:
                res = eval_group(mdf, grp, t_eval)
                if res is None:
                    continue
 
                typ, sig_name, val = res
                state, ok = compute_status(val, typ, True)
 
                if not ok:
                    key = (grp["name"])
                    if key not in logged:
                        logged.add(key)
                        culprits.append({
                            "MF4 Name": fname,
                            "Time (s)": t_fail,
                            "Component": grp["name"],
                            "Signal": sig_name,
                            "Type": typ,
                            "Value": state
                        })
 
            if not culprits:
                out.append({
                    "MF4 Name": fname,
                    "Time (s)": t_fail,
                    "Component": "NOT FOUND",
                    "Signal": "",
                    "Type": "",
                    "Value": "FAULT DETECTED BUT COMPONENT NOT FOUND"
                })
            else:
                out.extend(culprits)
 
        prev = cur
 
    return out
 
# ============================================================
# MAIN
# ============================================================
 
def main():
    files = []
    for pat in MF4_PATTERNS:
        files.extend(glob.glob(os.path.join(MF4_FOLDER, pat)))
 
    all1, all2 = [], []
 
    for fp in sorted(files):
        fname = os.path.basename(fp)
        print("Processing:", fname)
 
        try:
            mdf = MDF(fp)
        except:
            print("Skip file (open error)")
            continue
 
        all1.extend(sheet1_logic(mdf, fname))
        all2.extend(sheet2_logic(mdf, fname))
 
        mdf.close()
 
    with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as w:
        pd.DataFrame(all1).to_excel(w, "HVIL_Timing", index=False)
        pd.DataFrame(all2).to_excel(w, "HVIL_Failure_RCA", index=False)
 
    print("✅ DONE:", OUTPUT_FILE)
 
 
if __name__ == "__main__":
    main()