"""Spain in the world economy: Streamlit dashboard.
Run locally:  streamlit run streamlit_app.py
Needs refresh.py in the same folder (exact name) and requirements.txt."""
import json, os
from datetime import datetime, timezone
import pandas as pd
import altair as alt
import streamlit as st
import refresh

st.set_page_config(page_title="Spain in the world economy", layout="wide")
COL = {"Spain": "#c8102e", "EUR/USD": "#c8102e", "United States": "#1f4e9c",
       "Germany": "#6b7b86", "Euro area": "#d49a00"}
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data.json")

@st.cache_data(ttl=6 * 3600, show_spinner="Pulling the latest data from the sources...")
def load():
    """Re-pulls from the sources at most every 6 hours. If it raises, nothing is
    cached, so 'last successful refresh' only moves when a pull really worked."""
    series = refresh.build()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with open(CACHE, "w") as f:
            json.dump(dict(refreshed_at=now, indicators=series), f)
    except OSError:
        pass
    return now, series

def get_data():
    try:
        now, series = load()
        return now, series, None
    except Exception as e:
        if os.path.exists(CACHE):
            d = json.load(open(CACHE))
            return d["refreshed_at"], d["indicators"], f"Live refresh failed ({e!r}). Showing the last saved copy."
        st.error(f"Could not pull data and no saved copy exists: {e!r}")
        st.stop()

def to_date(p):
    if "Q" in p: return pd.Period(p.replace("-", ""), freq="Q").to_timestamp()
    return pd.to_datetime(p + ("-01" if len(p) == 7 else "-01-01"))

refreshed, indicators, warn = get_data()

st.title("Spain in the world economy")
st.caption("Spain compared with the euro area, Germany and the United States, using data from "
           "central banks, statistical agencies and international organisations.")

with st.sidebar:
    st.header("View")
    topic = st.radio("Topic", ["All", "Markets", "Prices and jobs", "Growth and external"])
    window = st.radio("Time window", ["5 years", "10 years", "Since 2005"], index=1)
    fx_mode = st.radio("Exchange rate display", ["Level", "Rebased to 100"])
    if st.button("Refresh now"):
        load.clear(); st.rerun()

newest = max(v for s in indicators for v in s["latest"].values())
c1, c2 = st.columns(2)
c1.metric("Last successful refresh (UTC)", refreshed.replace("T", " ")[:16],
          help="When the pipeline last pulled data from the sources.")
c2.metric("Newest observation in the data", newest,
          help="What the data describe. Each chart shows its own latest date.")
if warn: st.warning(warn)

group = {"Markets": "markets", "Prices and jobs": "prices", "Growth and external": "growth"}.get(topic)
cutoff = None if window == "Since 2005" else pd.Timestamp.now() - pd.DateOffset(years=int(window.split()[0]))
shown = [s for s in indicators if group is None or s["group"] == group]

for i in range(0, len(shown), 2):
    cols = st.columns(2)
    for col, s in zip(cols, shown[i:i + 2]):
        with col.container(border=True):
            st.subheader(s["title"])
            st.caption(f"{s['units']} · {s['frequency']}")
            frames = []
            for name, pts in s["series"].items():
                df = pd.DataFrame(pts, columns=["p", "v"]); df["d"] = df["p"].map(to_date)
                if cutoff is not None: df = df[df["d"] >= cutoff]
                if df.empty: continue
                if s["id"] == "fx" and fx_mode == "Rebased to 100":
                    df["v"] = df["v"] / df["v"].iloc[0] * 100
                df["name"] = name; df["period"] = df["p"]
                frames.append(df)
            if frames:
                long = pd.concat(frames)
                names = list(long["name"].unique())
                chart = (alt.Chart(long)
                    .mark_line(point=(s["frequency"] == "Annual"))
                    .encode(x=alt.X("d:T", title=None),
                            y=alt.Y("v:Q", title=None, scale=alt.Scale(zero=False)),
                            color=alt.Color("name:N", title=None, legend=alt.Legend(orient="bottom"),
                                            scale=alt.Scale(domain=names, range=[COL.get(n, "#6b7b86") for n in names])),
                            size=alt.condition(alt.FieldOneOfPredicate("name", ["Spain", "EUR/USD"]),
                                               alt.value(3.5), alt.value(1.6)),
                            tooltip=[alt.Tooltip("name:N", title="Series"),
                                     alt.Tooltip("period:N", title="Period"),
                                     alt.Tooltip("v:Q", title="Value", format=".2f")])
                    .properties(height=300).interactive(bind_y=False))
                st.altair_chart(chart, use_container_width=True)
            st.caption("Latest: " + " · ".join(f"{k} {v}" for k, v in s["latest"].items()))
            with st.expander("Source, method and how to check"):
                st.markdown(f"**Source:** {s['source']}  \n**Transformation:** {s['transform']}")
                for u in s["urls"]: st.markdown(f"- [{u.split('/')[2]}]({u})")
