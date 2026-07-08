import streamlit as st
import tempfile
import os
import time
import pandas as pd
from asammdf import MDF
import plotly.express as px

from modules.signal import run_signal
from modules.OMC_RootCauseInsights import run_omc
from modules.HVS_Shutoff_Insights import run_shutoff
from modules.HV_StartupInsight import run_hv_startup
from modules.HVIL_Insights import run_hvil
from modules.KL30c_Insights import run_kl30c

st.set_page_config(layout="wide")

# ✅ ================= CSS =================
st.markdown("""
<style>
[data-testid="stAppViewContainer"] { background-color: #f2f2f2; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stFileUploader"] { background: transparent !important; border: none !important; }

div[data-testid="stTextInput"] > div {
    background-color: white !important;
    border-radius: 8px;
    border: 1px solid #d1d5db;
    padding: 2px;
}
input { background-color: white !important; color: black !important; }

.block-container { padding: 2rem; }

.header-box {
    background: linear-gradient(90deg, #2b6cb0, #3b82f6);
    padding: 25px 20px;
    border-radius: 12px;
    color: white;
    font-size: 30px;
    font-weight: bold;
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.section-box {
    background-color: #f9fafb;
    padding: 20px;
    margin-top: 15px;
    border-radius: 12px;
}

.stButton > button {
    width: 100%;
    border-radius: 8px;
}
</style>
""", unsafe_allow_html=True)

# ✅ ================= HEADER =================
st.markdown("""
<div class="header-box">
    <div>Vehicle Logs Analyzer</div>
    <div style="font-size:30px;">⚠️</div>
</div>
""", unsafe_allow_html=True)

# ✅ ================= UPLOAD =================
st.markdown('<div class="section-box">', unsafe_allow_html=True)

uploaded_files = st.file_uploader(
    "⬆ Upload MF4 Files", type=["mf4", "MF4"], accept_multiple_files=True
)

st.markdown('</div>', unsafe_allow_html=True)

# ✅ ================= SIGNAL =================
st.markdown('<div class="section-box">', unsafe_allow_html=True)

st.markdown("### 🔍 Signal Search")
col1, col2, col3 = st.columns(3)

with col1:
    signal_name = st.text_input("Signal Name")

with col2:
    num_value = st.text_input("Numeric Value")

with col3:
    str_value = st.text_input("String Value")

st.markdown('</div>', unsafe_allow_html=True)

# ✅ ================= OPTIONS =================
st.markdown('<div class="section-box">', unsafe_allow_html=True)

st.markdown("### ✅ Analysis Modules")

colA, colB = st.columns(2)

with colA:
    opt1 = st.checkbox("HV Startup Time")
    opt3 = st.checkbox("HVIL Failure RCA")
    opt5 = st.checkbox("ISO Failure RCA")     # not implemented below (kept as-is)
    opt7 = st.checkbox("OMC RCA")

with colB:
    opt2 = st.checkbox("HV Shutdown Analysis")
    opt4 = st.checkbox("KL30c RCA")
    opt6 = st.checkbox("Precharge RCA")       # not implemented below (kept as-is)

st.markdown('</div>', unsafe_allow_html=True)

# ✅ ================= BUTTON =================
run_button = st.button("▶ Run Analysis")

# ✅ ================= LOGIC =================
if run_button:

    if not uploaded_files:
        st.warning("Upload MF4 files first")
        st.stop()

    if num_value:
        try:
            num_value = float(num_value)
        except:
            st.error("Invalid numeric value")
            st.stop()
    else:
        num_value = None

    if str_value == "":
        str_value = None

    progress = st.progress(0)
    status_placeholder = st.empty()

    # outputs
    signal_rows = []
    omc_s1, omc_s2 = [], []
    shut_s1, shut_s2 = [], []
    st_s1 = []
    hvil_rows = []
    kl30_timing = []
    kl30_rca = []

    # ✅ FILE LOOP
    for idx, file in enumerate(uploaded_files):
        status_placeholder.info(f"Processing: {file.name}")

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mf4") as tmp:
            tmp.write(file.getvalue())
            temp_path = tmp.name

        mdf = None
        try:
            mdf = MDF(temp_path)

            if signal_name:
                res = run_signal(mdf, file.name, signal_name, str_value, num_value)
                signal_rows.extend(res)

            if opt1:
                st_s1.extend(run_hv_startup(mdf, file.name))

            if opt3:
                hvil_rows.extend(run_hvil(mdf, file.name))

            if opt4:
                timing_rows, rca_rows = run_kl30c(mdf, file.name)
                kl30_timing.extend(timing_rows)
                kl30_rca.extend(rca_rows)

            if opt2:
                s1, s2 = run_shutoff(mdf, file.name)
                shut_s1.extend(s1)
                shut_s2.extend(s2)

            if opt7:
                s1, s2 = run_omc(mdf, file.name)
                omc_s1.extend(s1)
                omc_s2.extend(s2)

        except Exception as e:
            status_placeholder.warning(f"Failed: {file.name} ({e})")

        finally:
            try:
                if mdf is not None:
                    mdf.close()
            except:
                pass
            try:
                os.remove(temp_path)
            except:
                pass

        progress.progress((idx + 1) / len(uploaded_files))

    status_placeholder.success("✅ Processing Completed")

    # ===================== ADVANCED DASHBOARD (ONLY SELECTED MODULES) =====================
    st.markdown('<div class="section-box">', unsafe_allow_html=True)
    enable_dash = st.toggle("📊 Enable Advanced Dashboard (only selected modules)", value=True)
    st.markdown('</div>', unsafe_allow_html=True)

    if enable_dash:
        # DataFrames (created once)
        df_startup = pd.DataFrame(st_s1) if st_s1 else pd.DataFrame()
        df_hvil = pd.DataFrame(hvil_rows) if hvil_rows else pd.DataFrame()
        df_kl_t = pd.DataFrame(kl30_timing) if kl30_timing else pd.DataFrame()
        df_kl_r = pd.DataFrame(kl30_rca) if kl30_rca else pd.DataFrame()
        df_sh_s1 = pd.DataFrame(shut_s1) if shut_s1 else pd.DataFrame()
        df_sh_s2 = pd.DataFrame(shut_s2) if shut_s2 else pd.DataFrame()
        df_omc_s1 = pd.DataFrame(omc_s1) if omc_s1 else pd.DataFrame()
        df_omc_s2 = pd.DataFrame(omc_s2) if omc_s2 else pd.DataFrame()

        # ---------- Selected modules only: Summary ----------
        st.markdown("## ✅ Summary (selected modules only)")

        cols = st.columns(5)

        # Use session_state instead of nonlocal (fixes SyntaxError)
        if "metric_col_i" not in st.session_state:
            st.session_state.metric_col_i = 0
        st.session_state.metric_col_i = 0  # reset per run for consistent layout

        def _put_metric(label, value):
            i = st.session_state.metric_col_i
            cols[i].metric(label, value)
            st.session_state.metric_col_i = (i + 1) % len(cols)

        _put_metric("MF4 processed", len(uploaded_files))

        if opt1:
            _put_metric("HV Startup cycles", int(len(df_startup)))
            if len(df_startup) and "dt HV_Ready ( Ignition on -- HV Ready)" in df_startup.columns:
                df_startup["dt HV_Ready ( Ignition on -- HV Ready)"] = pd.to_numeric(
                    df_startup["dt HV_Ready ( Ignition on -- HV Ready)"], errors="coerce"
                )
                if df_startup["dt HV_Ready ( Ignition on -- HV Ready)"].notna().any():
                    _put_metric(
                        "Avg HV Ready (s)",
                        f"{df_startup['dt HV_Ready ( Ignition on -- HV Ready)'].mean():.2f}"
                    )

        if opt3:
            hvil_fail = 0
            if len(df_hvil) and "Failure Reason" in df_hvil.columns:
                hvil_fail = int((df_hvil["Failure Reason"] != "No Failure").sum())
            _put_metric("HVIL failures", hvil_fail)

        if opt4:
            kl_open_events = int(df_kl_r["Open Stat"].notna().sum()) if (len(df_kl_r) and "Open Stat" in df_kl_r.columns) else 0
            kl_close_events = int(df_kl_r["Close Stat"].notna().sum()) if (len(df_kl_r) and "Close Stat" in df_kl_r.columns) else 0
            _put_metric("KL30c Open RCA", kl_open_events)
            _put_metric("KL30c Close RCA", kl_close_events)

        if opt2:
            shut_events = int(len(df_sh_s1)) if len(df_sh_s1) else 0
            disc_fail = int((df_sh_s1.get("Active Discharge Failed?", "") == "YES").sum()) if len(df_sh_s1) else 0
            _put_metric("Shutoff events", shut_events)
            _put_metric("Discharge Failed (YES)", disc_fail)

        if opt7:
            omc_events = int(len(df_omc_s1)) if len(df_omc_s1) else 0
            omc_red = int((df_omc_s2.get("Type", "") == "RED").sum()) if len(df_omc_s2) else 0
            omc_amb = int((df_omc_s2.get("Type", "") == "AMB").sum()) if len(df_omc_s2) else 0
            _put_metric("OMC events", omc_events)
            _put_metric("OMC RED", omc_red)
            _put_metric("OMC AMB", omc_amb)

        # ---------- File-wise score (only if at least one selected module exists) ----------
        if any([opt1, opt2, opt3, opt4, opt7]):
            st.markdown("### 🧾 File-wise Health Score (ranking)")

            all_files = sorted([f.name for f in uploaded_files])
            score_rows = []

            for f in all_files:
                score = 0

                # HVIL scoring
                if opt3 and len(df_hvil) and "MF4 Name" in df_hvil.columns:
                    d = df_hvil[df_hvil["MF4 Name"].astype(str) == str(f)]
                    if len(d) and "Failure Reason" in d.columns:
                        score += int((d["Failure Reason"] == "HVIL Open").sum()) * 2
                        score += int((d["Failure Reason"] == "Service Disconnect Pressed").sum()) * 2
                        score += int(d["Failure Reason"].astype(str).str.contains("Transient", na=False).sum()) * 1

                # Shutdown scoring
                if opt2 and len(df_sh_s1) and "MF4_file" in df_sh_s1.columns:
                    d = df_sh_s1[df_sh_s1["MF4_file"].astype(str) == str(f)]
                    if len(d):
                        score += len(d) * 1
                        score += int((d.get("Active Discharge Failed?", "") == "YES").sum()) * 3
                        if "Shutoff Reason" in d.columns:
                            score += int(d["Shutoff Reason"].astype(str).str.contains("EMERGENCY", case=False, na=False).sum()) * 3
                            score += int(d["Shutoff Reason"].astype(str).str.contains("REVERS", case=False, na=False).sum()) * 2
                            score += int(d["Shutoff Reason"].astype(str).str.contains("NORMAL", case=False, na=False).sum()) * 1

                # KL30c scoring
                if opt4 and len(df_kl_r) and "MF4" in df_kl_r.columns:
                    d = df_kl_r[df_kl_r["MF4"].astype(str) == str(f)]
                    score += int(d["Open Stat"].notna().sum()) * 1 if "Open Stat" in d.columns else 0
                    score += int(d["Close Stat"].notna().sum()) * 1 if "Close Stat" in d.columns else 0

                # OMC scoring
                if opt7 and len(df_omc_s1) and "MF4 Name" in df_omc_s1.columns:
                    d = df_omc_s1[df_omc_s1["MF4 Name"].astype(str) == str(f)]
                    if len(d) and "Value" in d.columns:
                        vv = pd.to_numeric(d["Value"], errors="coerce")
                        score += int((vv == 3).sum()) * 3
                        score += int((vv == 2).sum()) * 2
                        score += int((vv == 1).sum()) * 1

                score_rows.append({"MF4": f, "Score": score})

            df_score = pd.DataFrame(score_rows).sort_values("Score", ascending=False)
            st.dataframe(df_score, use_container_width=True)

            if len(df_score):
                fig = px.bar(df_score.head(20), x="MF4", y="Score", title="Top 20 problematic MF4 (by score)")
                fig.update_layout(xaxis_tickangle=-45)
                st.plotly_chart(fig, use_container_width=True)

        # ---------- Module tabs (only selected) ----------
        tab_names = []
        tab_keys = []

        if opt1:
            tab_names.append("HV Startup")
            tab_keys.append("startup")
        if opt3:
            tab_names.append("HVIL")
            tab_keys.append("hvil")
        if opt4:
            tab_names.append("KL30c")
            tab_keys.append("kl30c")
        if opt2:
            tab_names.append("Shutdown")
            tab_keys.append("shutdown")
        if opt7:
            tab_names.append("OMC")
            tab_keys.append("omc")

        if tab_names:
            st.markdown("## 📌 Module Dashboards")
            tabs = st.tabs(tab_names)

            for i, key in enumerate(tab_keys):
                with tabs[i]:
                    # ================== HV STARTUP ==================
                    if key == "startup":
                        if len(df_startup):
                            st.markdown("### HV Startup cycles")

                            if "dt HV_Ready ( Ignition on -- HV Ready)" in df_startup.columns:
                                df_startup["dt HV_Ready ( Ignition on -- HV Ready)"] = pd.to_numeric(
                                    df_startup["dt HV_Ready ( Ignition on -- HV Ready)"], errors="coerce"
                                )

                            c1, c2, c3 = st.columns(3)
                            c1.metric("Cycles", len(df_startup))
                            if "dt HV_Ready ( Ignition on -- HV Ready)" in df_startup.columns and df_startup["dt HV_Ready ( Ignition on -- HV Ready)"].notna().any():
                                c2.metric("Avg HV Ready (s)", f"{df_startup['dt HV_Ready ( Ignition on -- HV Ready)'].mean():.2f}")
                                c3.metric("Max HV Ready (s)", f"{df_startup['dt HV_Ready ( Ignition on -- HV Ready)'].max():.2f}")

                            if all(c in df_startup.columns for c in ["MF4 Name", "Cycle num"]):
                                st.dataframe(
                                    df_startup.sort_values(["MF4 Name", "Cycle num"], ascending=True),
                                    use_container_width=True
                                )
                            else:
                                st.dataframe(df_startup, use_container_width=True)

                            if "dt HV_Ready ( Ignition on -- HV Ready)" in df_startup.columns:
                                d = df_startup.dropna(subset=["dt HV_Ready ( Ignition on -- HV Ready)"]).copy()
                                if len(d) and "Cycle num" in d.columns:
                                    fig = px.bar(
                                        d, x="Cycle num", y="dt HV_Ready ( Ignition on -- HV Ready)",
                                        color="MF4 Name" if "MF4 Name" in d.columns else None,
                                        title="HV Ready time by cycle"
                                    )
                                    st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No HV Startup data found.")

                    # ================== HVIL ==================
                    elif key == "hvil":
                        if len(df_hvil):
                            st.markdown("### HVIL Root Cause")

                            if "Time (s)" in df_hvil.columns:
                                df_hvil["Time (s)"] = pd.to_numeric(df_hvil["Time (s)"], errors="coerce")

                            only_fail = st.checkbox(
                                "Show only failures (exclude 'No Failure')",
                                value=True,
                                key="hvil_fail_only_tab"
                            )
                            d = df_hvil.copy()
                            if only_fail and "Failure Reason" in d.columns:
                                d = d[d["Failure Reason"] != "No Failure"]

                            if all(c in d.columns for c in ["MF4 Name", "Time (s)"]):
                                st.dataframe(
                                    d.sort_values(["MF4 Name", "Time (s)"], ascending=True),
                                    use_container_width=True
                                )
                            else:
                                st.dataframe(d, use_container_width=True)

                            if len(d) and "Failure Reason" in d.columns:
                                rc = d["Failure Reason"].fillna("NA").astype(str).value_counts().reset_index()
                                rc.columns = ["Failure Reason", "Count"]
                                fig = px.bar(rc, x="Failure Reason", y="Count", title="HVIL Failure Reasons")
                                st.plotly_chart(fig, use_container_width=True)

                            if len(d) and "Signal" in d.columns:
                                sc = d["Signal"].fillna("NA").astype(str).value_counts().head(25).reset_index()
                                sc.columns = ["Signal", "Count"]
                                fig = px.bar(sc, x="Signal", y="Count", title="Top HVIL signals")
                                fig.update_layout(xaxis_tickangle=-45)
                                st.plotly_chart(fig, use_container_width=True)

                            if len(d) and "Time (s)" in d.columns and d["Time (s)"].notna().any():
                                dd = d.dropna(subset=["Time (s)"])
                                y_col = "Signal" if "Signal" in dd.columns else ("Display State" if "Display State" in dd.columns else None)
                                if y_col is not None:
                                    fig = px.scatter(
                                        dd, x="Time (s)", y=y_col,
                                        color="Failure Reason" if "Failure Reason" in dd.columns else None,
                                        hover_data=dd.columns,
                                        title="HVIL Timeline"
                                    )
                                    st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No HVIL data found.")

                    # ================== KL30c ==================
                    elif key == "kl30c":
                        if len(df_kl_t) or len(df_kl_r):
                            st.markdown("### KL30c Timing")
                            if len(df_kl_t):
                                for c in ["Open Start", "Open End", "Open Time", "Close Start", "Close End", "Close Time", "Ign_to_35_Time"]:
                                    if c in df_kl_t.columns:
                                        df_kl_t[c] = pd.to_numeric(df_kl_t[c], errors="coerce")

                                if all(c in df_kl_t.columns for c in ["MF4", "Open Start"]):
                                    st.dataframe(
                                        df_kl_t.sort_values(["MF4", "Open Start"], ascending=True),
                                        use_container_width=True
                                    )
                                else:
                                    st.dataframe(df_kl_t, use_container_width=True)

                                if "Ign_to_35_Time" in df_kl_t.columns and df_kl_t["Ign_to_35_Time"].notna().any():
                                    fig = px.histogram(
                                        df_kl_t.dropna(subset=["Ign_to_35_Time"]),
                                        x="Ign_to_35_Time", nbins=30,
                                        title="Ignition → KL30c Stat 35 distribution"
                                    )
                                    st.plotly_chart(fig, use_container_width=True)

                            st.markdown("### KL30c RCA")
                            if len(df_kl_r):
                                for c in ["Open Time", "Close Time", "Open Stat", "Close Stat"]:
                                    if c in df_kl_r.columns:
                                        df_kl_r[c] = pd.to_numeric(df_kl_r[c], errors="coerce")

                                sort_cols = [c for c in ["MF4", "Open Time", "Close Time"] if c in df_kl_r.columns]
                                if sort_cols:
                                    st.dataframe(df_kl_r.sort_values(sort_cols, ascending=True), use_container_width=True)
                                else:
                                    st.dataframe(df_kl_r, use_container_width=True)

                                def _explode(series):
                                    out = []
                                    for x in series.fillna("").astype(str).tolist():
                                        out.extend([p.strip() for p in x.split(",") if p.strip()])
                                    return out

                                open_counts = pd.Series(_explode(df_kl_r.get("Open Component", pd.Series(dtype=str)))).value_counts().head(20)
                                close_counts = pd.Series(_explode(df_kl_r.get("Close Component", pd.Series(dtype=str)))).value_counts().head(20)

                                c1, c2 = st.columns(2)
                                with c1:
                                    if len(open_counts):
                                        tmp = open_counts.reset_index()
                                        tmp.columns = ["Component", "Count"]
                                        fig = px.bar(tmp, x="Component", y="Count", title="Top Open components")
                                        fig.update_layout(xaxis_tickangle=-45)
                                        st.plotly_chart(fig, use_container_width=True)
                                    else:
                                        st.info("No Open component RCA entries.")
                                with c2:
                                    if len(close_counts):
                                        tmp = close_counts.reset_index()
                                        tmp.columns = ["Component", "Count"]
                                        fig = px.bar(tmp, x="Component", y="Count", title="Top Close components")
                                        fig.update_layout(xaxis_tickangle=-45)
                                        st.plotly_chart(fig, use_container_width=True)
                                    else:
                                        st.info("No Close component RCA entries.")
                        else:
                            st.info("No KL30c data found.")

                    # ================== SHUTDOWN ==================
                    elif key == "shutdown":
                        if len(df_sh_s1) or len(df_sh_s2):
                            st.markdown("### Shutdown events")
                            if len(df_sh_s1):
                                for c in ["Shutoff Start", "Shutoff End", "Duration (dtShutoff)"]:
                                    if c in df_sh_s1.columns:
                                        df_sh_s1[c] = pd.to_numeric(df_sh_s1[c], errors="coerce")

                                if all(c in df_sh_s1.columns for c in ["MF4_file", "Shutoff Start"]):
                                    st.dataframe(
                                        df_sh_s1.sort_values(["MF4_file", "Shutoff Start"], ascending=True),
                                        use_container_width=True
                                    )
                                else:
                                    st.dataframe(df_sh_s1, use_container_width=True)

                                if "Shutoff Reason" in df_sh_s1.columns:
                                    rr = df_sh_s1["Shutoff Reason"].fillna("NA").astype(str).value_counts().reset_index()
                                    rr.columns = ["Shutoff Reason", "Count"]
                                    fig = px.bar(rr, x="Shutoff Reason", y="Count", title="Shutoff reason counts")
                                    st.plotly_chart(fig, use_container_width=True)

                                if "Duration (dtShutoff)" in df_sh_s1.columns and df_sh_s1["Duration (dtShutoff)"].notna().any():
                                    fig = px.histogram(
                                        df_sh_s1.dropna(subset=["Duration (dtShutoff)"]),
                                        x="Duration (dtShutoff)", nbins=30,
                                        title="dtShutoff distribution"
                                    )
                                    st.plotly_chart(fig, use_container_width=True)

                            st.markdown("### Shutdown Display (RED/AMB hits)")
                            if len(df_sh_s2):
                                if "Timestamp" in df_sh_s2.columns:
                                    df_sh_s2["Timestamp"] = pd.to_numeric(df_sh_s2["Timestamp"], errors="coerce")

                                sort_cols = [c for c in ["MF4 Name", "Timestamp"] if c in df_sh_s2.columns]
                                if sort_cols:
                                    st.dataframe(df_sh_s2.sort_values(sort_cols, ascending=True), use_container_width=True)
                                else:
                                    st.dataframe(df_sh_s2, use_container_width=True)

                                if "Signal Name" in df_sh_s2.columns and len(df_sh_s2):
                                    top = df_sh_s2["Signal Name"].fillna("NA").astype(str).value_counts().head(20).reset_index()
                                    top.columns = ["Signal Name", "Count"]
                                    fig = px.bar(top, x="Signal Name", y="Count", title="Top Shutdown display signals")
                                    fig.update_layout(xaxis_tickangle=-45)
                                    st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No Shutdown data found.")

                    # ================== OMC ==================
                    elif key == "omc":
                        if len(df_omc_s1) or len(df_omc_s2):
                            st.markdown("### OMC events")
                            if len(df_omc_s1):
                                if "Timestamp" in df_omc_s1.columns:
                                    df_omc_s1["Timestamp"] = pd.to_numeric(df_omc_s1["Timestamp"], errors="coerce")
                                if "Value" in df_omc_s1.columns:
                                    df_omc_s1["Value"] = pd.to_numeric(df_omc_s1["Value"], errors="coerce")

                                sort_cols = [c for c in ["MF4 Name", "Timestamp"] if c in df_omc_s1.columns]
                                if sort_cols:
                                    st.dataframe(df_omc_s1.sort_values(sort_cols, ascending=True), use_container_width=True)
                                else:
                                    st.dataframe(df_omc_s1, use_container_width=True)

                                if "OMC Signal" in df_omc_s1.columns:
                                    pareto = df_omc_s1["OMC Signal"].fillna("NA").astype(str).value_counts().head(25).reset_index()
                                    pareto.columns = ["OMC Signal", "Count"]
                                    fig = px.bar(pareto, x="OMC Signal", y="Count", title="Top OMC signals")
                                    fig.update_layout(xaxis_tickangle=-45)
                                    st.plotly_chart(fig, use_container_width=True)

                            st.markdown("### OMC OneMoreChance (RED/AMB)")
                            if len(df_omc_s2):
                                if "Timestamp" in df_omc_s2.columns:
                                    df_omc_s2["Timestamp"] = pd.to_numeric(df_omc_s2["Timestamp"], errors="coerce")

                                sort_cols = [c for c in ["MF4 Name", "Timestamp"] if c in df_omc_s2.columns]
                                if sort_cols:
                                    st.dataframe(df_omc_s2.sort_values(sort_cols, ascending=True), use_container_width=True)
                                else:
                                    st.dataframe(df_omc_s2, use_container_width=True)

                                if "Type" in df_omc_s2.columns:
                                    td = df_omc_s2["Type"].fillna("NA").astype(str).value_counts().reset_index()
                                    td.columns = ["Type", "Count"]
                                    fig = px.bar(td, x="Type", y="Count", title="OMC Display Type counts")
                                    st.plotly_chart(fig, use_container_width=True)
                        else:
                            st.info("No OMC data found.")

        else:
            st.info("No analysis module selected, so nothing to visualize.")

    # ✅ NO DATA CHECK (keep as-is)
    if not any([
        signal_rows,
        st_s1,
        hvil_rows,
        kl30_timing,
        kl30_rca,
        shut_s1,
        shut_s2,
        omc_s1,
        omc_s2
    ]):
        st.warning("⚠️ No Data Found")
        st.stop()

    # ✅ SAVE (unique output per run/session)
    output_file = f"final_result_{int(time.time())}.xlsx"

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:

        if signal_rows:
            pd.DataFrame(signal_rows).to_excel(writer, sheet_name="Signal", index=False)

        if st_s1:
            pd.DataFrame(st_s1).to_excel(writer, sheet_name="HV_Startup", index=False)

        if hvil_rows:
            pd.DataFrame(hvil_rows).to_excel(writer, sheet_name="HVIL_RootCause", index=False)

        if kl30_timing:
            pd.DataFrame(kl30_timing).to_excel(writer, sheet_name="KL30c_Timing", index=False)

        if kl30_rca:
            pd.DataFrame(kl30_rca).to_excel(writer, sheet_name="KL30c_RCA", index=False)

        if shut_s1:
            pd.DataFrame(shut_s1).to_excel(writer, sheet_name="Shutdown", index=False)

        if shut_s2:
            pd.DataFrame(shut_s2).to_excel(writer, sheet_name="Shutdown_Display", index=False)

        if omc_s1:
            pd.DataFrame(omc_s1).to_excel(writer, sheet_name="OMC_Events", index=False)

        if omc_s2:
            pd.DataFrame(omc_s2).to_excel(writer, sheet_name="OMC_Display", index=False)

    with open(output_file, "rb") as f:
        st.download_button("📥 Download Excel", f, file_name=output_file)