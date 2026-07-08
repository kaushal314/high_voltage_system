import streamlit as st
import tempfile
import os
import time
import pandas as pd
from asammdf import MDF
import plotly.graph_objects as go

from modules.signal import run_signal
from modules.OMC_RootCauseInsights import run_omc
from modules.HVS_Shutoff_Insights import run_shutoff
from modules.HV_StartupInsight import run_hv_startup
from modules.HVIL_Insights import run_hvil
from modules.KL30c_Insights import run_kl30c

st.set_page_config(layout="wide")

# ================= SESSION STATE (to persist dashboard after download) =================
if "analysis_done" not in st.session_state:
    st.session_state.analysis_done = False
if "last_results" not in st.session_state:
    st.session_state.last_results = {}
if "last_output_file" not in st.session_state:
    st.session_state.last_output_file = None
if "download_clicked" not in st.session_state:
    st.session_state.download_clicked = False


def _on_download_click():
    # download triggers rerun in streamlit; keep dashboard visible
    st.session_state.download_clicked = True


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


# -------- helpers to avoid plotly "bytes not JSON serializable" ----------
def _to_json_safe(x):
    if isinstance(x, (bytes, bytearray)):
        try:
            return x.decode("utf-8", errors="replace")
        except Exception:
            return str(x)
    if isinstance(x, dict):
        return {str(_to_json_safe(k)): _to_json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        t = [_to_json_safe(v) for v in x]
        return t if not isinstance(x, tuple) else tuple(t)
    return x

def df_make_json_safe(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    out.columns = [str(_to_json_safe(c)) for c in out.columns]
    obj_cols = out.select_dtypes(include=["object"]).columns
    for c in obj_cols:
        out[c] = out[c].map(_to_json_safe)
    return out

def _top5_rows_and_time_chart(df, file_col, time_col, title, unit="s"):
    """
    Shows Top-5 MF4 by MAX(time_col).
    But table shows FULL ROW from df where that MAX occurs (same as Excel row).
    Graph shows max time values.
    """
    if df is None or df.empty:
        st.info(f"No data for {title}")
        return

    df = df_make_json_safe(df)

    if file_col not in df.columns or time_col not in df.columns:
        st.info(f"{title}: columns missing: {file_col}, {time_col}")
        return

    d = df.copy()
    d[time_col] = pd.to_numeric(d[time_col], errors="coerce")
    d = d.dropna(subset=[time_col])

    if d.empty:
        st.info(f"{title}: no numeric values")
        return

    # pick row index of max time per file
    idx = d.groupby(file_col)[time_col].idxmax()
    per_file_max_rows = d.loc[idx].copy()

    # top5 by time
    top5_rows = per_file_max_rows.sort_values(time_col, ascending=False).head(5)

    st.markdown(f"### {title} — Top 5 MF4 (full rows @ max time)")
    st.dataframe(top5_rows, use_container_width=True, height=260)

    top5_plot = top5_rows[[file_col, time_col]].copy()
    top5_plot[time_col] = top5_plot[time_col].round(3)

    x_pos = list(range(len(top5_plot)))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=x_pos,
        y=top5_plot[time_col],
        text=(top5_plot[time_col].astype(str) + f" {unit}"),
        textposition="outside",
        customdata=top5_plot[[file_col]].values,
        hovertemplate=(
            "<b>MF4</b>: %{customdata[0]}<br>"
            f"<b>Max Time</b>: %{{y:.3f}} {unit}<extra></extra>"
        )
    ))

    fig.update_layout(
        title=title,
        xaxis=dict(
            title="",
            tickmode="array",
            tickvals=x_pos,
            ticktext=[""] * len(x_pos),
            showticklabels=False
        ),
        yaxis=dict(title=f"Time ({unit})"),
        margin=dict(l=20, r=20, t=60, b=20),
    )

    ymax = float(top5_plot[time_col].max()) if len(top5_plot) else 0.0
    fig.update_yaxes(range=[0, ymax * 1.15 if ymax > 0 else 1])

    st.plotly_chart(fig, use_container_width=True)


# ✅ ================= LOGIC =================
if run_button:
    st.session_state.analysis_done = False
    st.session_state.last_results = {}
    st.session_state.last_output_file = None
    st.session_state.download_clicked = False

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

    # ✅ NO DATA CHECK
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

    # DataFrames (sanitized for plotly)
    df_startup = df_make_json_safe(pd.DataFrame(st_s1)) if st_s1 else pd.DataFrame()
    df_hvil    = df_make_json_safe(pd.DataFrame(hvil_rows)) if hvil_rows else pd.DataFrame()
    df_kl_t    = df_make_json_safe(pd.DataFrame(kl30_timing)) if kl30_timing else pd.DataFrame()
    df_kl_rca  = df_make_json_safe(pd.DataFrame(kl30_rca)) if kl30_rca else pd.DataFrame()
    df_sh_s1   = df_make_json_safe(pd.DataFrame(shut_s1)) if shut_s1 else pd.DataFrame()
    df_sh_s2   = df_make_json_safe(pd.DataFrame(shut_s2)) if shut_s2 else pd.DataFrame()
    df_omc_s1  = df_make_json_safe(pd.DataFrame(omc_s1)) if omc_s1 else pd.DataFrame()
    df_omc_s2  = df_make_json_safe(pd.DataFrame(omc_s2)) if omc_s2 else pd.DataFrame()
    df_signal  = df_make_json_safe(pd.DataFrame(signal_rows)) if signal_rows else pd.DataFrame()

    # Save results for persistence after download click
    st.session_state.last_results = {
        "uploaded_count": len(uploaded_files),
        "opt1": opt1, "opt2": opt2, "opt3": opt3, "opt4": opt4, "opt7": opt7,
        "df_startup": df_startup,
        "df_hvil": df_hvil,
        "df_kl_t": df_kl_t,
        "df_sh_s1": df_sh_s1,
        "df_omc_s1": df_omc_s1
    }

    # ✅ SAVE (unique output per run/session)
    output_file = f"final_result_{int(time.time())}.xlsx"

    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:

        if not df_signal.empty:
            df_signal.to_excel(writer, sheet_name="Signal", index=False)

        if not df_startup.empty:
            df_startup.to_excel(writer, sheet_name="HV_Startup", index=False)

        if not df_hvil.empty:
            df_hvil.to_excel(writer, sheet_name="HVIL_RootCause", index=False)

        if not df_kl_t.empty:
            df_kl_t.to_excel(writer, sheet_name="KL30c_Timing", index=False)

        if not df_kl_rca.empty:
            df_kl_rca.to_excel(writer, sheet_name="KL30c_RCA", index=False)

        if not df_sh_s1.empty:
            df_sh_s1.to_excel(writer, sheet_name="Shutdown", index=False)

        if not df_sh_s2.empty:
            df_sh_s2.to_excel(writer, sheet_name="Shutdown_Display", index=False)

        if not df_omc_s1.empty:
            df_omc_s1.to_excel(writer, sheet_name="OMC_Events", index=False)

        if not df_omc_s2.empty:
            df_omc_s2.to_excel(writer, sheet_name="OMC_Display", index=False)

    st.session_state.analysis_done = True
    st.session_state.last_output_file = output_file


# ===================== DASHBOARD (SHOW even after download click rerun) =====================
if st.session_state.analysis_done and st.session_state.last_results:
    st.markdown('<div class="section-box">', unsafe_allow_html=True)
    st.markdown("## 📊 Dashboard (click module tab to view)")
    st.markdown('</div>', unsafe_allow_html=True)

    r = st.session_state.last_results

    # ---- Summary metrics (ONLY 3 KPIs)
    st.markdown("### ✅ Summary")
    k1, k2, k3 = st.columns(3)
    k1.metric("MF4 processed", r.get("uploaded_count", "-"))
    k2.metric("HV Ready rows", len(r["df_startup"]) if r.get("opt1") else "-")
    k3.metric("HVIL rows", len(r["df_hvil"]) if r.get("opt3") else "-")

    # ---- Tabs
    tab_names, tab_keys = [], []
    if r.get("opt1"): tab_names.append("HV Startup"); tab_keys.append("hv_startup")
    if r.get("opt3"): tab_names.append("HVIL"); tab_keys.append("hvil")
    if r.get("opt4"): tab_names.append("KL30c"); tab_keys.append("kl30c")
    if r.get("opt2"): tab_names.append("Shutdown"); tab_keys.append("shutdown")
    if r.get("opt7"): tab_names.append("OMC"); tab_keys.append("omc")

    if not tab_names:
        st.info("No module selected for dashboard.")
    else:
        tabs = st.tabs(tab_names)
        for t, key in zip(tabs, tab_keys):
            with t:
                if key == "hv_startup":
                    df_startup = r["df_startup"]
                    if len(df_startup) and "dt HV_Ready ( Ignition on -- HV Ready)" in df_startup.columns:
                        _top5_rows_and_time_chart(
                            df_startup,
                            file_col="MF4 Name",
                            time_col="dt HV_Ready ( Ignition on -- HV Ready)",
                            title="HV Startup: HV Ready time",
                            unit="s"
                        )
                    else:
                        st.info("HV Startup: required column not found / no rows")

                elif key == "hvil":
                    df_hvil = r["df_hvil"]
                    if len(df_hvil) and "Time (s)" in df_hvil.columns:
                        _top5_rows_and_time_chart(
                            df_hvil,
                            file_col="MF4 Name",
                            time_col="Time (s)",
                            title="HVIL: latest event time in file",
                            unit="s"
                        )
                    else:
                        st.info("HVIL: required column not found / no rows")

                elif key == "kl30c":
                    df_kl_t = r["df_kl_t"]
                    if len(df_kl_t) and "Ign_to_35_Time" in df_kl_t.columns:
                        _top5_rows_and_time_chart(
                            df_kl_t,
                            file_col="MF4",
                            time_col="Ign_to_35_Time",
                            title="KL30c: Ignition → Stat35 time",
                            unit="s"
                        )
                    else:
                        st.info("KL30c: required column not found / no rows")

                elif key == "shutdown":
                    df_sh_s1 = r["df_sh_s1"]
                    if len(df_sh_s1) and "Duration (dtShutoff)" in df_sh_s1.columns:
                        _top5_rows_and_time_chart(
                            df_sh_s1,
                            file_col="MF4_file",
                            time_col="Duration (dtShutoff)",
                            title="Shutdown: dtShutoff duration",
                            unit="s"
                        )
                    else:
                        st.info("Shutdown: required column not found / no rows")

                elif key == "omc":
                    df_omc_s1 = r["df_omc_s1"]
                    if len(df_omc_s1) and "Timestamp" in df_omc_s1.columns:
                        _top5_rows_and_time_chart(
                            df_omc_s1,
                            file_col="MF4 Name",
                            time_col="Timestamp",
                            title="OMC: latest event timestamp in file",
                            unit="s"
                        )
                    else:
                        st.info("OMC: required column not found / no rows")


# ===================== DOWNLOAD (does not remove dashboard) =====================
if st.session_state.last_output_file and os.path.exists(st.session_state.last_output_file):
    with open(st.session_state.last_output_file, "rb") as f:
        st.download_button(
            "📥 Download Excel",
            data=f,
            file_name=os.path.basename(st.session_state.last_output_file),
            on_click=_on_download_click
        )