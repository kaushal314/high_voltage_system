#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Unified MF4 HV report (Logger + CANape) with 4 sheets:
  • Sheet 1: HV_Results (original column flow preserved)
  • Sheet 2: Failure_Timeline (HVNA bit earliest time)
  • Sheet 3: HvFailureDisplay (earliest non-zero Display/Telltale; SAFE treated as zero)
  • Sheet 4: HvHvilRootCause (component-wise HVIL status at display time; non-OK marked)

Rules you requested:
- Ignition ON = {2,3,"ON","IGN_ON"}; 2→3 is not a new cycle.
- HVIL==42, KL30c==35, ISO: 31 then earliest of {40,41} must succeed first; only then HV-Ready can be accepted.
- HvFailureDisplay: earliest non-zero (numeric !=0 OR non-numeric not "SAFE"/"0"); "SAFE" treated as zero.
- HvHvilRootCause: at HVIL display time, mark component HVIL signals with non-OK values
  (numeric !=1 OR text in {"OPEN","ERROR","SNA"}). Because signals are live, sampling is:
  exact → nearest-left → nearest-right within +2s → nearest within ±100s.
- Suffix/leaf matching for display/telltale and ALL HVIL component signals
  so dynamic prefixes like "18EFFA00x." are handled automatically.

Output Excel sheets:
  1) HV_Results (unchanged order)
  2) Failure_Timeline
  3) HvFailureDisplay
  4) HvHvilRootCause
"""

import os
import glob
import math
import numpy as np
import pandas as pd
from asammdf import MDF

# ----------------------------------------------------
# SETTINGS
# ----------------------------------------------------

def run_startup(mdf, file_name):
    fname = file_name

    VERBOSE = True
    PROGRESS_EVERY = 5
    EPS = 1e-9
    LIMIT_S = None
    MERGE_GAP_S = 1.0
    COMPUTE_PRECHARGE = False   # keep Sheet 1 precharge dt columns blank by default

    # Root-cause timing (LIVE signals)
    COMP_WIN_FWD_SMALL = 2.0     # accept nearest-right value only within +2 s
    COMP_WIN_FALLBACK  = 100.0   # if nothing else, accept closest sample within ±100 s

    # ----------------------------------------------------
    # DISPLAY / TELLTALE (Sheet 3)
    # ----------------------------------------------------
    DISPLAY_BASE = [
        "hvs_o_HvilDispErr_u2",
        "hvs_o_Kl30cDispErr_u2",
        "hvs_o_PrchrgDispErr_u2",
        "hvs_o_IsoWarnDispStat_u2",
        "hvs_o_IsoFailDispStat_u2",
        "hvs_o_ContactWeldDispStat_u2",
        "hvs_o_BmmComLostDispStat_u2",
        "hvs_o_CrashDrvgDispStat_u2",
        "hvs_o_CrashStandstillDispStat_u2",
        "hvs_o_EmgStopDispStat_u2",
        "hvs_o_OneMoreChanceDispStat_u2",
    ]
    TELLTALE_BASE = [
        "hvs_o_DisplHvTelltaleAmber_u2",
        "hvs_o_DisplHvTelltaleRed_u2",
    ]

    # ----------------------------------------------------
    # HVIL COMPONENT ROOT-CAUSE (Sheet 4)
    # ----------------------------------------------------
    HVIL_COMPONENTS_BASE = [
        "pmc2_g_IfaceBmmHvilStat_u2",
        "pmc2_g_IfaceBrcceHvilStat_u2",
        "pmc2_g_IfaceDccb1Loop1HvilStat_u2",
        "pmc2_g_IfaceDccb1Loop2HvilStat_u2",
        "pmc2_g_IfaceDccb1Loop3HvilStat_u2",
        "pmc2_g_IfacePtice1HVILStat_u2",
        "pmc2_g_IfacePtice2HVILStat_u2",
        "pmc2_g_IfaceDccb2HvilVehSideStat_u2",
        "pmc2_g_IfaceDclceHvilStat_u2",
    ]

    # ----------------------------------------------------
    # ALIASES (Sheet 1 & 2 needs)
    # ----------------------------------------------------
    ALIASES = {

        "IGN": [
            "IgnSw_Stat_SCA",
            "Backbone_CAN.IgnSw_Stat_SCA",
            "SCA_C2.IgnSw_Stat_SCA",
            "CAN4.SCA_C2.IgnSw_Stat_SCA",
        ],

        "HVIL_CAN": [
            "Backbone_CAN.HVS_HvilStatNum_CPC6",
            "HVS_HvilStatNum_CPC6",
        ],
        "HVIL_XCP": [
            "CPC6_XCP.hvs_o_HvilStatNum_u8",
            "hvs_o_HvilStatNum_u8",
        ],
        "HVIL_TARGET": 42,

        "KL30C_CAN": [
            "Backbone_CAN.HVS_KL30cStatNum_CPC6",
            "HVS_KL30cStatNum_CPC6",
        ],
        "KL30C_XCP": [
            "CPC6_XCP.hvs_o_HvsKL30cStatNumCpc6_u8",
            "hvs_o_HvsKl30cStatNumCpc6_u8",
            "hvs_o_HvsKL30cStatNumCpc6_u8",
        ],
        "KL30C_TARGET": 35,

        "ISO_CAN": [
            "Backbone_CAN.HVS_IsoStatNum_CPC6",
            "HVS_IsoStatNum_CPC6",
        ],
        "ISO_XCP": [
            "CPC6_XCP.hvs_o_HvsIsoStatNumCpc6_u8",
            "hvs_o_HvsIsoStatNumCpc6_u8",
        ],
        "ISO_START": 31,
        "ISO_ENDS": [40, 41],

        "BMM": [
            "bmm_i_HbContStat_u4",
            "CPC6_XCP.bmm_i_HbContStat_u4",
        ],
        "BMM_CLOSED_TOKEN": "ALL CONTACTORS CLOSED",

        "HVB_CONT": [
            "HVB_Cont_Stat",
            "Backbone_CAN.HVB_Cont_Stat",
        ],
        "HVREADY_NUMERIC": [
            "HVS_HvRdy_CPC6",
            "Backbone_CAN.HVS_HvRdy_CPC6",
        ],

        "LONGTEST": [
            "Backbone_CAN.hvs_m_FlgLongTest",
            "hvs_m_FlgLongTest",
            "CPC6_XCP.hvs_m_FlgLongTest",
        ],

        "VEH_SUBVAR": ["ptconf_g_VehSubVariant_u8"],
        "VEH_EPTO":   ["ptconf_g_VehEPTOType_u8"],
        "VEH_CLASS":  ["ptconf_g_VehClass_u8"],
        "VEH_BRAND":  ["ptconf_g_VehBrand_u8"],

        "PCH_CAN": [
            "Backbone_CAN.HVS_PreChrgStatNum_CPC6",
            "HVS_PreChrgStatNum_CPC6",
        ],
        "PCH_XCP": [
            "CPC6_XCP.hvs_o_HvsPreChrgStatNumCpc6_u8",
            "hvs_o_HvsPreChrgStatNumCpc6_u8",
        ],
        "PCH_STAGE1_STARTS": [32,31],
        "PCH_STAGE1_END": 100,
        "PCH_COMPLETE": 36,

        "HVNA_CAN": [],
        "HVNA_XCP": [
            "CPC6_XCP.hvs_g_HvRdyNotAllowedCpc6_u32",
            "hvs_g_HvRdyNotAllowedCpc6_u32",
        ],
        "HVNA_BITS": {
            0: "Global_HVIL_Open",
            1: "Isolation_resistance_below_Threshold",
            2: "Ignition_off_Normal_Shutdown",
            3: "IGN_SNA",
            4: "Manual_Emergency_Button_Pressed",
            5: "Aux_Contactors_welded",
            6: "Main_Contactors_welded",
            7: "No_Isolation_Information",
            8: "Short_isolation_measure_failed",
            9: "Battery_strings_missing",
            10: "Charging_short_circuit",
            11: "Fuel_Cell_communication_lost",
            12: "HV_One_More_Chance_over",
            13: "Crash",
            14: "BMS_lost_communication",
            15: "Vehicle_not_in_standstill",
            16: "Aux_Contactor_Mismatch",
            17: "Main_Contactor_Mismatch",
            18: "Main_Contactor_open_in_driving",
            19: "Voltage_Plausible_Check_Failed",
            20: "PreCharge_Unsuccessful",
            21: "KL30c_Error",
            22: "Integrity_Check_Failed",
            23: "Invalid_Variant_selection",
            24: "Energy_management_low_SOC",
            25: "PTI_Error_drive_inhibit",
            26: "ePTO_Contactor_Open_Mismatch",
            27: "Fuel_Cell_contactor_welding",
        },
    }

    # ----------------------------------------------------
    # Helpers
    # ----------------------------------------------------
    def norm_str(x):
        if isinstance(x, (bytes, bytearray)):
            try:
                x = x.decode("utf-8", errors="ignore")
            except:
                x = str(x)

        s = str(x).strip().upper()
        s = s.replace("_", " ")
        s = " ".join(s.split())
        return s

    def try_float(x):
        try: return float(x)
        except: return None

    def best_samples(sig):
        try:
            p = sig.physical().samples
            return p if len(p) else sig.samples
        except:
            return sig.samples

    def is_ign_on_value(v):
        fv = try_float(v)

        # ✅ numeric cases (different logs)
        if fv is not None:
            if int(round(fv)) in (1,2,3):   # <-- FIX (add 1)
                return True

        # ✅ string cases
        s = norm_str(v)
        if s in {"ON", "IGN_ON", "TRUE"}:
            return True

        return False

    def all_occ(mdf, names):
        out=[]
        for nm in names:
            if nm in mdf.channels_db:
                for tup in mdf.channels_db[nm]:
                    g, i = _normalize_occ_tuple(tup)
                    out.append({"group":g,"index":i,"name":nm})
        return out

    def get_sig(mdf,occ):
        return mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])

    def collect_group(mdf,can,xcp):
        out=[]
        for nm in can:
            for occ in all_occ(mdf,[nm]):
                out.append({"sig":get_sig(mdf,occ),"source":"CAN","name":nm})
        for nm in xcp:
            for occ in all_occ(mdf,[nm]):
                out.append({"sig":get_sig(mdf,occ),"source":"XCP","name":nm})
        return out

    def collect_list(mdf,names,src="ANY"):
        out=[]
        for nm in names:
            for occ in all_occ(mdf,[nm]):
                out.append({"sig":get_sig(mdf,occ),"source":src,"name":nm})
        return out

    def search_value(sig,target,t0,t1):
        
        t = np.array(sig.timestamps, copy=True)
        v = np.array(best_samples(sig), copy=True)

        if len(t)==0: return None
        tgt=int(target)
        t1_eff=t1 if (t1 and np.isfinite(t1)) else t[-1]
        i0=int(np.searchsorted(t,t0,"left"))
        i1=int(np.searchsorted(t,t1_eff,"right"))
        for i in range(i0,i1):
            fv=try_float(v[i])
            if fv is not None and int(round(fv))==tgt: return float(t[i])
            if norm_str(v[i])==str(tgt): return float(t[i])
        return None

    def find_first(infos,target,t0,t1):
        for info in infos:
            ts=search_value(info["sig"],target,t0,t1)
            if ts is not None:
                return ts,info["source"],info["name"]
        return None,"",""

    def search_token(sig, token, t0, t1):
        v = np.array(best_samples(sig), copy=True)
        t = np.array(sig.timestamps, copy=True)

        if len(t) == 0:
            return None

        tok = norm_str(token)
        t1_eff = t1 if (t1 and np.isfinite(t1)) else t[-1]

        i0 = int(np.searchsorted(t, t0, "left"))
        i1 = int(np.searchsorted(t, t1_eff, "right"))

        for i in range(i0, i1):
            val = v[i]

            # ---- normalize ----
            if isinstance(val, (bytes, bytearray)):
                try:
                    val = val.decode("utf-8", errors="ignore")
                except:
                    pass

            s = norm_str(val)
            fv = try_float(val)

            # -------- STRING MATCH --------
            if s == tok:
                return float(t[i])

            # -------- NUMERIC MATCH --------
            # IMPORTANT: string enum ka numeric fallback
            if fv is not None:
                iv = int(round(fv))

                # case: ALL CONTACTORS CLOSED -> 2
                if tok == "ALL CONTACTORS CLOSED" and iv == 2:
                    return float(t[i])

                # generic fallback
                if str(iv) == tok:
                    return float(t[i])

        return None

    def find_token(infos,token,t0,t1):
        for info in infos:
            ts=search_token(info["sig"],token,t0,t1)
            if ts is not None:
                return ts,info["source"],info["name"]
        return None,"",""

    def detect_ign_edges(sig):
        t=np.array(sig.timestamps, copy=True)
        v=np.array(best_samples(sig), copy=True)

        if len(t)<2: return []
        edges=[]; prev=is_ign_on_value(v[0])
        for i in range(1,len(t)):
            cur=is_ign_on_value(v[i])
            if (not prev) and cur: edges.append(float(t[i]))
            prev=cur
        return edges

    def merge_edges(edges,gap):
        out=[]
        for e in sorted(edges):
            if not out or (e-out[-1])>gap: out.append(e)
        return out

    def read_constant_u8(mdf,names):
        for nm in names:
            if nm in mdf.channels_db and len(mdf.channels_db[nm])>0:
                g,i=_normalize_occ_tuple(mdf.channels_db[nm][0])
                sig=mdf.get(name=nm,group=g,index=i)
                v=best_samples(sig)
                if len(v):
                    fv=try_float(v[0])
                    return int(round(fv)) if fv is not None else str(v[0])
        return ""

    def any_equal_in_infos(infos,target,t0,t1):
        tgt=int(target)
        for info in infos:
            s=info["sig"]
            t=np.array(s.timestamps, copy=True)
            v=np.array(best_samples(s), copy=True)

            if len(t)==0: continue
            t1_eff=t1 if (t1 and np.isfinite(t1)) else t[-1]
            i0=int(np.searchsorted(t,t0,"left"))
            i1=int(np.searchsorted(t,t1_eff,"right"))
            for i in range(i0,i1):
                fv=try_float(v[i])
                if fv is not None and int(round(fv))==tgt: return True
                if norm_str(v[i])==str(tgt): return True
        return False

    def contiguous_duration(infos,starts,end,t0,t1):
        for info in infos:
            s=info["sig"]; t=np.array(s.timestamps, copy=True); v=np.array(best_samples(s), copy=True)
            if len(t)==0: continue
            t1_eff=t1 if (t1 and np.isfinite(t1)) else t[-1]
            t_start=None
            for st in starts:
                ts=search_value(s,st,t0,t1_eff)
                if ts is not None: t_start=ts; break
            if t_start is None: continue
            t_end=search_value(s,end,t_start,t1_eff)
            if t_end and t_end>=t_start: return t_start,t_end,t_end-t_start
        return None,None,""

    def bit_first_time(info,bit):
        s=info["sig"]
        
        t=np.array(s.timestamps, copy=True)
        v=np.array(best_samples(s), copy=True)

        if len(t)==0: return None
        mask=(1<<bit)
        for i in range(len(v)):
            fv=try_float(v[i])
            if fv is not None and (int(round(fv)) & mask): return float(t[i])
        return None

    # ---------- Suffix/leaf matching helpers ----------
    def _normalize_occ_tuple(tup):
        """asammdf channels_db tuple -> (group,index)."""
        if isinstance(tup,(list,tuple)) and len(tup)>=2:
            return int(tup[0]), int(tup[1])
        raise ValueError("Unexpected channels_db tuple shape")

    def occurrences_by_leaf(mdf, leaf_name):
        """
        Return occurrences for any channel whose key equals leaf_name
        or endswith '.' + leaf_name.
        """
        out=[]
        leaf=str(leaf_name)
        dot_leaf="."+leaf
        for key, occ_list in mdf.channels_db.items():
            if key==leaf or key.endswith(dot_leaf):
                for occ in occ_list:
                    g,i=_normalize_occ_tuple(occ)
                    out.append({"name":key,"group":g,"index":i})
        return out

    def collect_by_leaf_list(mdf, base_names):
        """Collect all occurrences by suffix for a list of leaf names."""
        items=[]
        for leaf in base_names:
            items.extend(occurrences_by_leaf(mdf, leaf))
        return items

    def group_by_leaf_variants(mdf, base_names):
        """Map leaf -> list of occurrences by suffix."""
        grouped={}
        for leaf in base_names:
            occs=occurrences_by_leaf(mdf, leaf)
            if occs:
                grouped.setdefault(leaf,[]).extend(occs)
        return grouped

    # ---- HvFailureDisplay: earliest non-zero; treat SAFE as zero
    def search_nonzero_with_value(sig):
        t=sig.timestamps; v=best_samples(sig)
        if len(t)==0: return None,None
        for i in range(len(t)):
            val=v[i]
            if isinstance(val,(bytes,bytearray)):
                try: val=val.decode("utf-8",errors="ignore")
                except: pass
            s=norm_str(val)
            if s=="SAFE":  # treat SAFE as zero
                continue
            fv=try_float(val)
            if fv is not None:
                if int(round(fv))!=0:
                    return float(t[i]), int(round(fv))
            else:
                if s not in {"0","ZERO"}:
                    return float(t[i]), val
        return None,None

    # ---- Sheet 4 sampling: exact -> left -> +2 s -> ±100 s nearest
    def sample_component_value(sig, tref, fwd_small=COMP_WIN_FWD_SMALL, fallback=COMP_WIN_FALLBACK):
        t=sig.timestamps; v=best_samples(sig)
        n=len(t)
        if n==0: return None, None, "no_data"
        # exact
        j=int(np.searchsorted(t, tref, "left"))
        if j<n and abs(t[j]-tref)<=EPS:
            return v[j], float(t[j]), "exact"
        # nearest-left (step-hold)
        jl=int(np.searchsorted(t, tref, "right"))-1
        if jl>=0:
            return v[jl], float(t[jl]), "left"
        # small nearest-right tolerance
        if j<n and (t[j]-tref)<=fwd_small:
            return v[j], float(t[j]), "near+"
        # fallback ±window nearest
        idx=int(np.argmin(np.abs(np.array(t)-tref)))
        if abs(t[idx]-tref)<=fallback:
            return v[idx], float(t[idx]), "nearest±"
        return None, None, "na"

    def interpret_hvil_component(val):
        if val is None: return "NO_DATA"
        s=norm_str(val)
        if s in {"SAFE"}: return "OK(SAFE)"
        if s in {"OPEN"}: return "OPEN(0)"
        if s in {"ERROR"}: return "ERROR(2)"
        if s in {"SNA"}: return "SNA(3)"
        fv=try_float(val)
        if fv is None: return f"VALUE={val}"
        code=int(round(fv))
        if code==1: return "OK(1)"
        if code==0: return "OPEN(0)"
        if code==2: return "ERROR(2)"
        if code==3: return "SNA(3)"
        return f"CODE({code})"

    def is_ok_value(val):
        s=norm_str(val)
        if s in {"OK","SAFE","1"}: return True
        fv=try_float(val)
        return (fv is not None and int(round(fv))==1)

    # ----------------------------------------------------
    # Vehicle Variant
    # ----------------------------------------------------
    def compute_variant(mdf):
        sub=read_constant_u8(mdf,ALIASES["VEH_SUBVAR"])
        epto=read_constant_u8(mdf,ALIASES["VEH_EPTO"])
        cls=read_constant_u8(mdf,ALIASES["VEH_CLASS"])

        def as_int(x):
            try: return int(x)
            except: return None

        sv=as_int(sub); cl=as_int(cls)

        if sv in (0,3): return "Gen3 Mercedes", epto
        if sv==1:
            if cl==70: return "BEV LH", epto
            if cl==71: return "Fuel Cell", epto
            if cl==63: return "eIntouro", epto
            return "Gen 3 DB", epto
        if sv is not None: return f"SV={sv}", epto
        return str(sub), epto

    # ----------------------------------------------------
    # Sheet 2 — Failure_Timeline (HVNA)
    # ----------------------------------------------------
    def build_failure_timeline(mdf, fname):
        rows = []
        hvna = collect_group(mdf, ALIASES["HVNA_CAN"], ALIASES["HVNA_XCP"])
        for bit, desc in ALIASES["HVNA_BITS"].items():
            tmin=None
            for info in hvna:
                t=bit_first_time(info, bit)
                if t is not None and (tmin is None or t<tmin):
                    tmin=t
            if tmin is not None:
                rows.append({
                    "MF4 Name": fname,
                    "Bit": f"Bit_{bit:02d}_{desc}",
                    "Time (s)": tmin,
                })
        return rows

    # ----------------------------------------------------
    # Sheet 3 — HvFailureDisplay (suffix matching)
    # ----------------------------------------------------
    def collect_display_telltale_rows(mdf, fname):
        rows = []
        display_grouped  = group_by_leaf_variants(mdf, DISPLAY_BASE)
        telltale_grouped = group_by_leaf_variants(mdf, TELLTALE_BASE)

        for leaf, occs in {**display_grouped, **telltale_grouped}.items():
            t_min = None
            v_min = None
            for occ in occs:
                try:
                    sig = mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])
                    t_found, v_found = search_nonzero_with_value(sig)  # SAFE=0 handled inside
                    if t_found is not None and (t_min is None or t_found < t_min):
                        t_min = t_found
                        v_min = v_found
                except Exception:
                    continue

            if t_min is not None:
                rows.append({
                    "MF4 Name": fname,
                    "Signal Name": leaf,
                    "Value": v_min,
                    "Time (s)": t_min,
                })

        return rows

    # ----------------------------------------------------
    # Sheet 4 — HvHvilRootCause (suffix matching)
    # ----------------------------------------------------
    def collect_hvil_root_cause_rows(mdf, fname, hvil_disp_time):
        rows=[]
        comp_occs = collect_by_leaf_list(mdf, HVIL_COMPONENTS_BASE)

        for occ in comp_occs:
            try:
                sig = mdf.get(name=occ["name"], group=occ["group"], index=occ["index"])
                val, ts_used, method = sample_component_value(sig, hvil_disp_time)
                if val is None:
                    continue
                if not is_ok_value(val):
                    leaf = occ["name"].split(".", 1)[-1]
                    rows.append({
                        "MF4 Name": fname,
                        "HVIL Display Time (s)": hvil_disp_time,
                        "Component Signal": leaf,
                        "Value": val,
                        "Interpretation": interpret_hvil_component(val),
                    })
            except Exception:
                continue

        return rows

    # ----------------------------------------------------
    # MAIN FILE PROCESS
   # ----------------------------------------------------


   

    # Vehicle variant
    variant,epto=compute_variant(mdf)

        # Ignition cycles (for Sheet 1)
        # Ignition cycles (for Sheet 1)
    # ✅ FINAL: CORRECT IGNITION EDGE DETECTION

    

        # Sheet 2 (HVNA)
    hvna_rows = build_failure_timeline(mdf, fname)
    # Sheet 3 (Display/Telltales)
    hvdisp_rows = collect_display_telltale_rows(mdf, fname)

    # HVIL display time → for root-cause
    hvil_disp_time=None
    for row in hvdisp_rows:
        if row["Signal Name"] == "hvs_o_HvilDispErr_u2":
            hvil_disp_time = row["Time (s)"]
            break

    # Sheet 4 (Root-cause)
    hvil_root_rows=[]
    if hvil_disp_time is not None:
        hvil_root_rows = collect_hvil_root_cause_rows(mdf, fname, hvil_disp_time)

    # ---- Sheet 1 ----
    rows1=[]

    # Collect signals for Sheet 1
    hvil=collect_group(mdf, ALIASES["HVIL_CAN"], ALIASES["HVIL_XCP"])
    kl30=collect_group(mdf, ALIASES["KL30C_CAN"], ALIASES["KL30C_XCP"])
    iso =collect_group(mdf, ALIASES["ISO_CAN"],  ALIASES["ISO_XCP"])
    bmm =collect_list(mdf, ALIASES["BMM"], "BMM")
    hvb =collect_list(mdf, ALIASES["HVB_CONT"], "CAN")
    hvr =collect_list(mdf, ALIASES["HVREADY_NUMERIC"], "CAN")
    long=collect_list(mdf, ALIASES["LONGTEST"], "ANY")
    # 🔥 FINAL: HVIL BASED CYCLE WITH MERGE FILTER

    
# ✅ STEP 1: IGN candidates (PRIMARY - only driver)
# ✅ STEP 1: IGN detection
    ign_edges = []

    for occ in all_occ(mdf, ALIASES["IGN"]):
        sig = get_sig(mdf, occ)
        ign_edges.extend(detect_ign_edges(sig))

    ign_pts = merge_edges(ign_edges, 1.0)


    # ✅ STEP 2: HVIL detection
    hvil_edges = []

    for info in hvil:
        sig = info["sig"]
        v = np.array(best_samples(sig), copy=True)
        t = np.array(sig.timestamps, copy=True)

        for i in range(1, len(v)):
            prev = try_float(v[i-1])
            cur  = try_float(v[i])

            if prev is not None and cur is not None:
                if int(round(prev)) != 42 and int(round(cur)) == 42:
                    if i > 10 and abs(t[i] - t[i-1]) > 0.01:
                        hvil_edges.append(float(t[i]))

    hvil_pts = merge_edges(hvil_edges, 5.0)


    # ✅ STEP 3: FINAL CYCLE POINTS (MOST IMPORTANT)
    if ign_pts:
        # ✅ normal case (Function + Smoke + WEB mostly)
        final_pts = ign_pts
    else:
        # ✅ fallback ONLY when IGN missing
        final_pts = [max(0, t - 0.55) for t in hvil_pts]


    ign_pts = final_pts




    # Precharge (optional)
    # if COMPUTE_PRECHARGE:
    #     pch=collect_group(mdf, ALIASES["PCH_CAN"], ALIASES["PCH_XCP"])
    # else:
    #     pch=[]
    # Precharge signals (always collected for HV-Ready logic)
    pch = collect_group(mdf, ALIASES["PCH_CAN"], ALIASES["PCH_XCP"])

    
    cycle_counter = 1

    for i, t_on in enumerate(ign_pts):

        if VERBOSE and i % PROGRESS_EVERY == 0:
            print("  Cycle", i + 1)

        t_next = ign_pts[i+1] if i < len(ign_pts)-1 else math.inf
        win_end = min(t_next, t_on+LIMIT_S) if LIMIT_S else t_next

        # ✅ force include HVB cycles if HVIL not present
        if ign_pts == [0]:
            t_hvb, _, _ = find_first(hvb, 2, 0, math.inf)
            if t_hvb:
                ign_pts = [t_hvb - 1]


        # ✅ prerequisites
        hvil_t, _, _ = find_first(hvil, ALIASES["HVIL_TARGET"], t_on, win_end)
        kl_t,  _, _ = find_first(kl30, ALIASES["KL30C_TARGET"], t_on, win_end)

        iso_end = None
        ends = []
        for e in ALIASES["ISO_ENDS"]:
            t_end, _, _ = find_first(iso, e, t_on, win_end)
            if t_end:
                ends.append(t_end)
        if ends:
            iso_end = min(ends)

        iso31 = None
        if iso_end is not None:
            for info in iso:
                iso31 = search_value(info["sig"], ALIASES["ISO_START"], t_on, iso_end)
                if iso31 is not None:
                    break


        # ✅ HV-Ready (correct priority)
        hv_rdy = None
        hv_ref = ""

        # 1️⃣ HVB
        t, _, _ = find_first(hvb, 2, t_on, win_end)
        if t:
            hv_rdy = t
            hv_ref = "HVB_CONT:2"

        # 2️⃣ BMM
        best_hv = None

        for info in bmm:
            t_val = search_token(info["sig"], ALIASES["BMM_CLOSED_TOKEN"], t_on, win_end)
            if t_val:
                if t_val >= t_on:
                    if best_hv is None or t_val < best_hv:
                        best_hv = t_val

        # ✅ DON'T overwrite HVB incorrectly
        if hv_ref != "HVB_CONT:2" and best_hv:
            hv_rdy = best_hv
            hv_ref = "BMM: ALL CONTACTORS CLOSED"


        # 3️⃣ HV flag
        if hv_rdy is None:
            t, _, _ = find_first(hvr, 1, t_on, win_end)
            if t:
                hv_rdy = t
                hv_ref = "HVREADY_FLAG:1"

        # 4️⃣ Precharge
        if hv_rdy is None and pch:
            t, _, _ = find_first(pch, ALIASES["PCH_COMPLETE"], t_on, win_end)
            if t:
                hv_rdy = t
                hv_ref = "PRECHARGE_COMPLETE:36"


        # ✅ prerequisite check
        prereq_ok = (
            hvil_t is not None and
            kl_t is not None and
            iso31 is not None and
            iso_end is not None
        )



        if prereq_ok and hv_rdy is not None:

            vals = [v for v in [hvil_t, kl_t, iso_end] if v is not None]
            latest = max(vals) if vals else t_on

            if hv_rdy >= latest - EPS:


                dt_hv   = hv_rdy - t_on
                dt_hvil = (hvil_t - t_on) if hvil_t else ""
                dt_kl30 = (kl_t  - t_on) if kl_t  else ""
                dt_iso  = (iso_end - iso31) if (iso_end and iso31) else ""

                if COMPUTE_PRECHARGE and pch:
                    _, _, dt_p1 = contiguous_duration(
                        pch,
                        ALIASES["PCH_STAGE1_STARTS"],
                        ALIASES["PCH_STAGE1_END"],
                        t_on,
                        win_end
                    )
                    t36, _, _ = find_first(pch, ALIASES["PCH_COMPLETE"], t_on, win_end)
                    dt_p2 = (t36 - t_on) if t36 else ""
                else:
                    dt_p1 = ""
                    dt_p2 = ""

                long_flag = "YES" if any_equal_in_infos(long, 1, t_on, win_end) else "NO"

                if epto == "":
                    epto_av = ""
                else:
                    try:
                        epto_av = "YES" if int(epto) != 0 else "NO"
                    except:
                        epto_av = "YES"

                rows1.append({
                    "MF4 Name": fname,
                    "Veh_Variant": variant,
                    "Epto Available?": epto_av,
                    "dt HV_Ready ( Ignition on -- HV Ready)": dt_hv,
                    "dt HVIL Closure": dt_hvil,
                    "dt Kl30c Success": dt_kl30,
                    "dt Isolation Check": dt_iso,
                    # "dt Precharge stage 1": dt_p1,
                    # "dt Precharge complete": dt_p2,
                    "Long test triggered?": long_flag,
                    "Cycle num": i+1,   # ✅ BEST (simple & correct)
                    "HV Ready Reference": hv_ref,
                })

        # ✅ increment (only if you still need it elsewhere)
        cycle_counter += 1



    return rows1, hvna_rows, hvdisp_rows, hvil_root_rows