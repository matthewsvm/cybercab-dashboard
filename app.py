import base64
import html
import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
import plotly.graph_objects as go
import plotly.io as pio

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from ca_activity import PATH as CPUC_PATH
from ca_activity import activity_rows, load_document as read_cpuc, sum_activity
from data_signature import file_signature
from model_rows import resolve_model_rows
from service_areas import PATH as AREAS_PATH
from service_areas import feature_collection, generated_at, load_document as read_areas
import tesla_cities
importlib.reload(tesla_cities)
from tesla_cities import HISTORY_PATH as CITY_HISTORY_PATH
from tesla_cities import OPERATOR_PATH
from tesla_cities import OTHER_OPERATORS
from tesla_cities import PATH as CITIES_PATH
from tesla_cities import (
    FORMULA_CHANGE_DATE, FORMULA_CHANGE_NOTE, all_cities_series, all_cities_totals,
    area_record, count_kind, estimate_text, format_date, format_estimate_number,
    format_split_number, format_sq_mi, load_cities, load_city_history,
    load_operator_estimates,     polygon_is_older, registry_as_of, selection_totals, status_label,
)

HISTORY_PATH = ROOT / "data" / "history.csv"
META_PATH = ROOT / "data" / "source_meta.json"

RED = "#E31937"
BG = "#0B0B0D"
CARD = "#16161A"
TEXT = "#F2F2F2"
MUTED = "#9A9AA3"
PALETTE = [RED, "#F2F2F2", "#4DA3FF", "#F5A623", "#7ED957", "#B388FF"]

pio.templates["cybercab_dark"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color=TEXT, size=16), colorway=PALETTE,
    xaxis=dict(showgrid=False, zeroline=False, linecolor="#2A2A30", tickcolor=MUTED,
               tickfont=dict(size=15, color=MUTED), title_font=dict(size=16, color=TEXT)),
    yaxis=dict(showgrid=False, zeroline=False, linecolor="#2A2A30", tickcolor=MUTED,
               tickfont=dict(size=15, color=MUTED), title_font=dict(size=16, color=TEXT)),
    legend=dict(font=dict(color=TEXT, size=16)),
    annotationdefaults=dict(font=dict(size=14, color=MUTED)),
))
pio.templates.default = "cybercab_dark"

st.set_page_config(page_title="Texas Robotaxi Fleet Tracker", page_icon="assets/favicon.png", layout="wide")

st.html(f"""
<style>
div[data-testid="stMetric"] {{background:{CARD}; border:1px solid #26262C; border-left:4px solid {RED};
  border-radius:12px; padding:20px 24px;}}
div[data-testid="stMetricValue"] {{font-size:2.8rem; font-weight:700;}}
div[data-testid="stMetricLabel"] p {{font-size:1rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.06em;}}
h1, h2, h3 {{letter-spacing:-.01em;}}
.cc-header {{display:flex; align-items:flex-start; justify-content:space-between; gap:16px;}}
.cc-title {{display:flex; align-items:center; gap:16px; margin:0; min-width:0;}}
.cc-title h1 {{margin:0; padding:0;}}
.cc-thumbs {{display:flex; gap:14px; flex:0 0 auto; margin-left:auto;}}
.cc-thumb {{width:110px; text-align:center;}}
.cc-thumb img {{width:110px; height:auto; display:block; background:transparent;}}
.cc-thumb span {{display:block; color:{MUTED}; font-size:1rem; margin-top:2px;}}
@media (max-width: 700px) {{
  .cc-header {{flex-direction:column;}}
  .cc-thumbs {{align-self:flex-end;}}
  .cc-thumb {{width:88px;}}
  .cc-thumb img {{width:88px;}}
}}
.cc-est {{display:inline-block; background:#3a2a10; color:#F5A623; font-weight:700;
  letter-spacing:.08em; font-size:1rem; padding:4px 10px; border-radius:999px;}}
</style>
""")

def _png_uri(name):
    raw = (ROOT / "assets" / "vehicles" / name).read_bytes()
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")

def _header_html():
    thumbs = (
        ("Cybercab", "cybercab-cartoon.png"),
        ("Model Y", "model-y-cartoon.png"),
    )
    figures = []
    for label, filename in thumbs:
        uri = _png_uri(filename)
        figures.append(
            f'<div class="cc-thumb"><img alt="{html.escape(label)}" src="{uri}">'
            f"<span>{html.escape(label)}</span></div>"
        )
    return (
        '<div class="cc-header"><div class="cc-title">'
        "<h1>Texas Robotaxi Fleet Tracker</h1></div>"
        f'<div class="cc-thumbs">{"".join(figures)}</div></div>'
    )

st.html(_header_html())
st.caption("Tesla Cybercab and Model Y robotaxi counts vs. other operators, from the public Texas DMV AV registry.")

def _require_signature(source_signature):
    # The tuple is the cache key. Hashing it is what drops a stale frame after
    # history.csv (or another data file) is replaced without a code edit.
    if not isinstance(source_signature, tuple) or len(source_signature) != 4:
        raise TypeError("source_signature must be a file_signature tuple")


@st.cache_data(ttl=3600)
def load(path: str, source_signature: tuple):
    _require_signature(source_signature)
    df = pd.read_csv(path, parse_dates=["date"])
    # Canonicalize model names, drop placeholder labels, and reuse the previous
    # snapshot's counts when the operator total is unchanged.
    df = pd.DataFrame(resolve_model_rows(df.to_dict("records")))
    df["date"] = pd.to_datetime(df["date"])
    df["count"] = pd.to_numeric(df["count"])
    df["operator_total"] = pd.to_numeric(df["operator_total"])
    df = (df.groupby(["date", "operator", "model"], as_index=False, sort=False)
            .agg({"count": "sum", "operator_total": "first", "source": "first", "quality": "first"}))
    return df

@st.cache_data(ttl=3600)
def load_city_file(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return load_cities(path)

@st.cache_data(ttl=3600)
def load_city_areas(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return read_areas(path)

@st.cache_data(ttl=3600)
def load_city_history_file(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return load_city_history(path)

@st.cache_data(ttl=3600)
def load_operator_file(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return load_operator_estimates(path)

def _linked(name, url):
    if name and url:
        return f"[{name}]({url})"
    return name or url or ""

def _dated_source(name, url, as_of):
    source = _linked(name, url)
    when = format_date(as_of)
    if source and when:
        return f"{source}, as of {when}"
    if when:
        return f"as of {when}"
    return source

def _city_choice_label(city):
    if city["state"]:
        return f"{city['city']}, {city['state']}"
    return city["city"]

def _metric_row(items):
    columns = st.columns(len(items))
    for column, (label, value) in zip(columns, items):
        column.metric(label, value)

def _texas_tesla_total(frame):
    latest = frame["date"].max()
    last = frame[frame["date"] == latest]
    totals = last.groupby("operator")["operator_total"].first()
    return int(totals.get("Tesla Robotaxi", 0)), latest

def _render_city_detail(city, areas_doc):
    place = _city_choice_label(city)
    st.subheader(place)
    if city["status_detail"]:
        st.caption(city["status_detail"])
    launched = format_date(city["launch_date"]) or "Not published"
    area_text = format_sq_mi(city["service_area_sq_mi"]) or "Not published"
    _metric_row([
        ("Status", status_label(city)),
        ("Launched", launched),
        ("Service area", area_text),
    ])
    launch_source = _dated_source(city["launch_source_name"], city["launch_source_url"], "")
    if launch_source:
        st.caption(f"Launch date source: {launch_source}.")
    area_source = _dated_source(
        city["service_area_sq_mi_source_name"],
        city["service_area_sq_mi_source_url"],
        city["service_area_sq_mi_as_of"],
    )
    if area_source:
        st.caption(f"Area size: {area_source}. Tesla does not publish an official square mileage for this city.")
    elif not city["service_area_sq_mi"]:
        st.caption("No public area size is on file.")
    if city["service_area_note"]:
        st.caption(city["service_area_note"])
    if not city["service_area_key"]:
        st.caption("No public polygon is in the cached service-area file for this city.")
    elif polygon_is_older(city):
        polygon_source = _dated_source(
            city["service_area_source_name"], city["service_area_source_url"], city["service_area_as_of"],
        )
        st.caption(
            f"The map below uses the cached boundary ({polygon_source}). "
            "It is older than the area measurement above, so later expansions are not drawn."
        )
    if city["notes"]:
        with st.expander("Estimate notes and sources"):
            st.markdown(city["notes"])

def _render_city_overview(pack, areas_doc, cities=None, show_context=True):
    cities = pack["cities"] if cities is None else cities
    rows = []
    for city in cities:
        rows.append({
            "City": _city_choice_label(city),
            "Status": status_label(city),
            "Launched": format_date(city["launch_date"]) or "—",
            "Estimated fleet": estimate_text(city),
            "What was counted": count_kind(city),
            "As of": format_date(city["est_as_of"]) or "—",
            "Source": city["est_source_name"] or "—",
            "Area": format_sq_mi(city["service_area_sq_mi"]) or "Not published",
        })
    frame = pd.DataFrame(rows)
    st.dataframe(frame, hide_index=True, width="stretch")
    if pack["overview_note"]:
        st.caption(pack["overview_note"])
    st.caption("Every fleet figure in this table is an estimate. A blank would say \"no public estimate\".")
    if not show_context:
        return
    if pack["not_operating"]:
        names = ", ".join(
            f"{item['city']}, {item['state']}" if item["state"] else item["city"]
            for item in pack["not_operating"]
        )
        source = pack["not_operating"][0]
        linked = _linked(source["source_name"], source["source_url"])
        extra = f" Source: {linked}." if linked else ""
        st.caption(f"Named, not operating, and not in the picker: {names}.{extra}")

TEXAS_OFFICIAL = "Texas (official TxDMV)"

def _city_picker(pack):
    """Empty selection is every Tesla city. Texas official is the statewide registry."""
    labels = [TEXAS_OFFICIAL] + [_city_choice_label(city) for city in pack["cities"]]
    by_label = {_city_choice_label(city): city for city in pack["cities"]}
    picks = st.multiselect(
        "Cities",
        labels,
        key="city_filter",
        placeholder="All cities",
        help="All cities is the larger of the Texas registry and the sum of Texas city estimates, "
             "plus the estimates for cities outside Texas. "
             "Texas (official TxDMV) is the statewide registry, with its longer history.",
    )
    st.caption(
        "All cities covers every operating Tesla Robotaxi city nationwide and includes Texas registry vehicles "
        "not assigned to a tracked city. Choose Texas (official TxDMV) for statewide registration counts only."
    )
    if TEXAS_OFFICIAL in picks:
        return "texas", []
    selected = [by_label[label] for label in picks if label in by_label]
    if not selected:
        return "all", list(pack["cities"])
    return "cities", selected

def _render_city_section(frame, pack, areas_doc, selected):
    st.subheader("Tesla Robotaxi cities")
    total, latest = _texas_tesla_total(frame)
    st.caption(
        f"Authoritative Texas total: {total:,} Tesla Robotaxi vehicles registered statewide "
        f"on {latest:%b %d, %Y} (TxDMV TxMCCS, cross-checked with fsddb). "
        "That number is not split by city. City figures are estimates."
    )
    if pack.get("error"):
        st.info(pack["error"])
    if not selected:
        if pack["cities"]:
            _render_city_overview(pack, areas_doc)
        elif not pack.get("error"):
            st.info("The city file has no cities yet.")
    elif len(selected) == 1:
        _render_city_detail(selected[0], areas_doc)
    else:
        _render_city_overview(pack, areas_doc, cities=selected, show_context=False)
    if pack.get("updated") and not pack.get("error"):
        st.caption(f"City file updated {format_date(pack['updated'])}. It is not produced by the Texas registry job.")

df = load(str(HISTORY_PATH), file_signature(HISTORY_PATH))
latest_date = df["date"].max()
EVENTS = [("2026-10-21", "Tesla Q3 earnings"), ("2026-10-30", "NHTSA response due")]

def add_events(fig, xmax, include_formula_change=False):
    for i, (d, label) in enumerate(EVENTS):
        if pd.Timestamp(d) <= xmax + pd.Timedelta(days=30):
            fig.add_vline(x=pd.Timestamp(d).timestamp() * 1000, line_dash="dash", line_color=MUTED,
                          annotation_text=label, annotation_position="top left" if i == 0 else "top right")
    if include_formula_change and pd.Timestamp(FORMULA_CHANGE_DATE) <= xmax + pd.Timedelta(days=30):
        fig.add_vline(x=pd.Timestamp(FORMULA_CHANGE_DATE).timestamp() * 1000,
                      line_dash="dash", line_color="#F5A623")
        fig.add_annotation(
            x=FORMULA_CHANGE_DATE, y=0.35, xref="x", yref="paper",
            text="Dec 28, 2026: formula change<br>(methodology, not a fleet jump)",
            showarrow=False, xanchor="right", align="right",
            bgcolor=CARD, bordercolor="#F5A623", borderpad=4,
            font=dict(color=TEXT, size=13),
        )
    return fig

def _optional_int(value):
    try:
        if value is None or pd.isna(value):
            return None
    except TypeError:
        if value is None:
            return None
    return int(value)

def _history_frame():
    rows = load_city_history_file(str(CITY_HISTORY_PATH), file_signature(CITY_HISTORY_PATH))
    frame = pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame(columns=[
            "date", "city", "est_fleet", "cybercab", "model_y",
            "source_name", "source_url", "quality",
        ])
    frame["date"] = pd.to_datetime(frame["date"])
    return frame

def _split_label(name, partial):
    if partial:
        return f"{name}, partly split"
    return name


def _total_metric(totals):
    if totals["total"] is None:
        return ("Tesla total", "no public estimate")
    if totals["is_floor"]:
        return ("Tesla total, at least", f"{totals['total']:,}")
    return ("Tesla total", f"{totals['total']:,}")


def _selection_title(cities):
    names = [city["city"] for city in cities]
    if len(names) == 1:
        return f"{names[0]} estimated fleet"
    return " + ".join(names) + " estimated fleet"


def _history_rows():
    return load_city_history_file(str(CITY_HISTORY_PATH), file_signature(CITY_HISTORY_PATH))


def _operator_rows():
    return load_operator_file(str(OPERATOR_PATH), file_signature(OPERATOR_PATH))


def _series_rows(cities, history):
    names = {city["city"] for city in cities}
    single = len(cities) == 1
    rows = []
    for record in history:
        if record["city"] not in names or record["est_fleet"] is None:
            continue
        floor = record["quality"] == "floor"
        total_name = "Tesla total" if single else record["city"] + (" (at least)" if floor else "")
        rows.append({"date": record["date"], "count": record["est_fleet"], "series": total_name})
        if record["cybercab"] is not None:
            cab_name = "Cybercab" if single else f"{record['city']} Cybercab"
            rows.append({"date": record["date"], "count": record["cybercab"], "series": cab_name})
        if record["model_y"] is not None:
            y_name = "Model Y" if single else f"{record['city']} Model Y"
            rows.append({"date": record["date"], "count": record["model_y"], "series": y_name})
    return rows


def _operator_series(cities, history, others):
    names = {city["city"] for city in cities}
    single = len(cities) == 1
    rows = []
    for record in history:
        if record["city"] not in names or record["est_fleet"] is None:
            continue
        label = "Tesla" if single else f"Tesla · {record['city']}"
        if record["quality"] == "floor":
            label += " (at least)"
        rows.append({
            "date": record["date"], "operator": label, "count": record["est_fleet"],
            "source_name": record["source_name"], "source_url": record["source_url"],
            "as_of": record["date"],
        })
    for record in others:
        if record["city"] not in names or record["est_fleet"] is None:
            continue
        label = record["operator"] if single else f"{record['operator']} · {record['city']}"
        rows.append({
            "date": record["date"], "operator": label, "count": record["est_fleet"],
            "source_name": record["source_name"], "source_url": record["source_url"],
            "as_of": record["as_of"] or record["date"],
        })
    return rows


def _missing_operator_note(cities, others):
    names = [city["city"] for city in cities]
    present = {
        (row["city"], row["operator"])
        for row in others
        if row["est_fleet"] is not None and row["city"] in names
    }
    if not any(city in names for city, _op in present):
        if len(names) == 1:
            return f"No public per-city counts for other operators in {names[0]}."
        return "No public per-city counts for other operators in " + ", ".join(names) + "."
    bits = []
    for name in names:
        missing = [op for op in OTHER_OPERATORS if (name, op) not in present]
        if missing:
            bits.append(f"{name}: no public per-city count for {', '.join(missing)}")
    return ". ".join(bits) + "."


def _day_labels(dates):
    parsed = pd.to_datetime(dates)
    return parsed.dt.strftime("%b ") + parsed.dt.day.astype(str) + parsed.dt.strftime(", %Y")


def _plot_category_line(frame, x, y, color):
    frame = frame.sort_values("date")
    frame["day"] = _day_labels(frame["date"])
    order = list(dict.fromkeys(frame["day"]))
    fig = px.line(frame, x="day", y=y, color=color, markers=True)
    fig.update_layout(xaxis_title=None, legend_title=None)
    fig.update_yaxes(showgrid=False, rangemode="tozero")
    fig.update_xaxes(showgrid=False, type="category", categoryorder="array", categoryarray=order)
    return fig


def _render_selected_fleet(cities):
    title = _selection_title(cities)
    history = _history_rows()
    others = _operator_rows()
    totals = selection_totals(cities, history)
    st.subheader(title)
    _metric_row([
        _total_metric(totals),
        (_split_label("Cybercab", totals["cybercab_partial"]), format_split_number(totals["cybercab"])),
        (_split_label("Model Y", totals["model_y_partial"]), format_split_number(totals["model_y"])),
        ("Status", status_label(cities[0])) if len(cities) == 1 else ("Cities", str(len(cities))),
    ])
    st.html('<span class="cc-est">ESTIMATE</span>')
    sources = []
    for city in cities:
        source = _dated_source(city["est_source_name"], city["est_source_url"], city["est_as_of"])
        if source:
            sources.append(f"{city['city']}: {source}.")
    note = "Not a TxDMV count. " + " ".join(sources)
    if totals["excluded"]:
        note += " Fort Worth is not added to the total. Tesla's Dallas region count already includes it."
    if totals["cybercab"] is None or totals["model_y"] is None:
        note += " Cybercab and Model Y say \"not split\" when a selected city has no published split."
    st.caption(note)

    st.subheader(f"{title} over time")
    trend = pd.DataFrame(_series_rows(cities, history))
    if trend.empty:
        st.info("No per-city Tesla estimate is on file for this selection.")
    else:
        trend["date"] = pd.to_datetime(trend["date"])
        fig = _plot_category_line(trend, "day", "count", "series")
        fig.update_layout(yaxis_title="Estimated vehicles")
        colors = {"Tesla total": RED, "Cybercab": "#F2F2F2", "Model Y": "#4DA3FF"}
        if set(trend["series"]).issubset(colors):
            fig.update_traces(marker_line_width=0)
            fig.for_each_trace(lambda trace: trace.update(line_color=colors.get(trace.name), marker_color=colors.get(trace.name)))
        day_count = trend["date"].nunique()
        began = trend["date"].min()
        history_note = f"City estimate history began {began:%b %d, %Y}."
        if day_count < 2:
            history_note += " One day is on file, so this is a marker rather than a trend."
        st.plotly_chart(fig, width="stretch")
        st.caption(history_note)

    st.subheader("Operator comparison")
    operator_rows = _operator_series(cities, history, others)
    operator_frame = pd.DataFrame(operator_rows)
    if operator_frame.empty:
        st.info(_missing_operator_note(cities, others))
        return
    operator_frame["date"] = pd.to_datetime(operator_frame["date"])
    latest_key = operator_frame.groupby("operator")["date"].transform("max")
    latest = operator_frame[operator_frame["date"] == latest_key].drop_duplicates("operator")
    latest = latest.sort_values("count")
    left, right = st.columns(2)
    bar = px.bar(latest, x="count", y="operator", orientation="h", text="count")
    bar.update_layout(xaxis_title="Estimated vehicles", yaxis_title=None)
    bar.update_traces(marker_color=RED, textfont_color=TEXT)
    bar.update_yaxes(showgrid=False)
    bar.update_xaxes(showgrid=False)
    left.plotly_chart(bar, width="stretch")
    line = _plot_category_line(operator_frame, "day", "count", "operator")
    line.update_layout(yaxis_title="Estimated vehicles")
    right.plotly_chart(line, width="stretch")
    other_bits = []
    seen = set()
    for record in others:
        if record["city"] not in {city["city"] for city in cities} or record["est_fleet"] is None:
            continue
        key = (record["city"], record["operator"], record["as_of"])
        if key in seen:
            continue
        seen.add(key)
        source = _dated_source(record["source_name"], record["source_url"], record["as_of"])
        if source:
            other_bits.append(f"{record['operator']} in {record['city']}: {source}.")
    st.caption("ESTIMATE. " + " ".join(other_bits) + " " + _missing_operator_note(cities, others))


def _render_all_cities(frame, cities):
    history = _history_rows()
    national = [row for row in _operator_rows() if row["city"] == "All" and row["est_fleet"] is not None]
    registry, registry_day = _texas_tesla_total(frame)
    registry_line = (frame[frame["operator"] == "Tesla Robotaxi"]
                     .groupby("date", as_index=False)["operator_total"].first())
    registry_by_date = {}
    for record in registry_line.itertuples(index=False):
        if not pd.isna(record.operator_total):
            registry_by_date[pd.Timestamp(record.date).strftime("%Y-%m-%d")] = int(record.operator_total)
    current_registry, current_registry_day = registry_as_of(
        registry_by_date, pd.Timestamp(registry_day).strftime("%Y-%m-%d")
    )
    totals = all_cities_totals(cities, history, current_registry)
    st.subheader("All cities estimated fleet")
    _metric_row([
        _total_metric(totals),
        (_split_label("Cybercab", totals["cybercab_partial"]), format_split_number(totals["cybercab"])),
        (_split_label("Model Y", totals["model_y_partial"]), format_split_number(totals["model_y"])),
        ("Cities", str(len(cities))),
    ])
    st.html('<span class="cc-est">ESTIMATE</span>')
    caption = (
        "All cities = max(Texas registry, Texas cities sum) + non-Texas cities, using the latest per-city estimates. "
    )
    if totals["total"] is not None:
        if current_registry is None:
            caption += (
                "No Texas registry count is on file, so the Texas portion uses the sum of Texas city estimates. "
                f"{totals['texas_cities']:,} in Texas cities + {totals['non_texas']:,} outside Texas = "
                f"{format_estimate_number(totals['total'], totals['is_floor'])}. "
            )
        else:
            caption += (
                f"max({current_registry:,} Texas registry on {format_date(current_registry_day)}, "
                f"{totals['texas_cities']:,} in Texas cities) + {totals['non_texas']:,} outside Texas = "
                f"{format_estimate_number(totals['total'], totals['is_floor'])}. "
            )
            if totals["unassigned_texas"]:
                caption += (
                    f"The Texas registry exceeds the Texas city estimates by {totals['unassigned_texas']:,} vehicles. "
                    "These unassigned vehicles are included once through the statewide registry. "
                )
            else:
                caption += (
                    "The Texas city estimates are at least as large as the Texas registry, "
                    "so the Texas portion uses the city sum without adding the registry on top. "
                )
    caption += (
        "When Dallas's region count is included, it already covers Fort Worth, so Fort Worth is not added separately. "
        "If any included city is a floor, such as Orlando, the total is a lower bound. "
        "The Cybercab and Model Y cards show only the cities that publish a split; "
        "unassigned Texas vehicles are not added to those split cards."
    )
    st.caption(caption)
    st.caption(FORMULA_CHANGE_NOTE)
    latest_rows = frame[frame["date"] == registry_day]
    tesla_rows = latest_rows[latest_rows["operator"] == "Tesla Robotaxi"]
    cybercab = int(tesla_rows.loc[tesla_rows["model"] == "Cybercab", "count"].sum())
    model_y = int(tesla_rows.loc[tesla_rows["model"] == "Model Y", "count"].sum())
    st.caption(
        f"Official Texas registry: {registry:,} Tesla Robotaxi vehicles "
        f"({cybercab:,} Cybercab, {model_y:,} Model Y) on {registry_day:%b %d, %Y}. "
        "TxDMV statewide, cross-checked with fsddb. This is the Texas-only count."
    )

    st.subheader("Tesla fleet over time")
    series = all_cities_series(cities, history, registry_by_date)
    estimate_points = [
        {"date": pd.Timestamp(point["date"]), "count": point["total"], "series": "All cities estimate"}
        for point in series
    ]
    registry_line = registry_line.rename(columns={"operator_total": "count"})
    registry_line["series"] = "Texas official registry"
    trend = pd.concat([registry_line, pd.DataFrame(estimate_points)], ignore_index=True)
    fig = px.line(trend, x="date", y="count", color="series", markers=True,
                  color_discrete_map={"Texas official registry": RED, "All cities estimate": "#F5A623"})
    fig.update_layout(yaxis_title="Vehicles", xaxis_title=None, legend_title=None, height=520)
    fig.update_yaxes(showgrid=False)
    fig.update_xaxes(showgrid=False)
    event_end = max([registry_day] + [point["date"] for point in estimate_points])
    add_events(fig, event_end, include_formula_change=True)
    st.plotly_chart(fig, width="stretch")
    chart_caption = (
        "The registry line is official Texas registrations. "
        "The all-cities estimate starts with the Dec 12, 2026 history file. "
        + FORMULA_CHANGE_NOTE
    )
    carried = [
        point for point in series
        if "registry_date" in point and point["registry_date"] != point["date"]
    ]
    if carried:
        chart_caption += (
            " For estimate dates without a same-day Texas registry count, the chart uses the latest earlier "
            "registry count, or the Texas city sum if no earlier registry count exists."
        )
    if series and totals["total"] is not None and (
        series[-1]["total"] != totals["total"]
    ):
        chart_caption += (
            f" The current total ({format_estimate_number(totals['total'], totals['is_floor'])}) uses the latest "
            "available registry and city estimates and may differ from the last chart point, "
            "which uses only the city estimates recorded on that day and the registry available then."
        )
    st.caption(chart_caption)

    st.subheader("Operator comparison")
    bars = [{
        "operator": "Tesla",
        "count": totals["total"],
        "text": format_estimate_number(totals["total"], totals["is_floor"]),
    }]
    for row in national:
        bars.append({"operator": row["operator"], "count": row["est_fleet"], "text": f"{row['est_fleet']:,}"})
    comparison = pd.DataFrame(bars).sort_values("count")
    left, right = st.columns(2)
    bar = px.bar(comparison, x="count", y="operator", orientation="h", text="text")
    bar.update_layout(xaxis_title="Estimated vehicles", yaxis_title=None, height=420)
    bar.update_traces(marker_color=RED, textfont_color=TEXT)
    bar.update_yaxes(showgrid=False)
    bar.update_xaxes(showgrid=False)
    left.plotly_chart(bar, width="stretch")
    national_line = pd.DataFrame([
        *[{"date": point["date"], "count": point["count"], "operator": "Tesla"}
          for point in estimate_points],
        *[{"date": pd.Timestamp(row["date"]), "count": row["est_fleet"], "operator": row["operator"]}
          for row in national],
    ])
    if not national_line.empty:
        line = _plot_category_line(national_line, "day", "count", "operator")
        line.update_layout(yaxis_title="Estimated vehicles", height=420)
        change_label = _day_labels(pd.Series([pd.Timestamp(FORMULA_CHANGE_DATE)])).iloc[0]
        if (national_line["date"] == pd.Timestamp(FORMULA_CHANGE_DATE)).any():
            line.add_shape(type="line", x0=change_label, x1=change_label, y0=0, y1=1,
                           xref="x", yref="paper", line=dict(dash="dash", color="#F5A623"))
            line.add_annotation(x=change_label, y=0.35, xref="x", yref="paper",
                                text="Dec 28, 2026: Tesla formula change",
                                showarrow=False, xanchor="right", bgcolor=CARD,
                                font=dict(color=TEXT, size=12))
        right.plotly_chart(line, width="stretch")
    bits = []
    for row in national:
        source = _dated_source(row["source_name"], row["source_url"], row["as_of"])
        bits.append(f"{row['operator']}: {source}.")
    missing = [name for name in OTHER_OPERATORS if name not in {row["operator"] for row in national}]
    missing_note = ""
    if missing:
        missing_note = " No cited national figure for " + ", ".join(missing) + "."
    st.caption(
        "ESTIMATE. National figures, not a sum of the city rows. "
        "Since Dec 28, 2026, Tesla is max(Texas registry, Texas cities sum) + non-Texas cities; "
        "the initial +502 difference from the previous city sum is a methodology change. "
        "The line chart shows Tesla's daily estimates; points before Dec 28, 2026 use the previous city-sum formula. "
        + " ".join(bits) + missing_note
    )


pack = load_city_file(str(CITIES_PATH), file_signature(CITIES_PATH))
areas_doc = load_city_areas(str(AREAS_PATH), file_signature(AREAS_PATH))
picker_mode, selected_cities = _city_picker(pack)
if picker_mode == "texas":
    st.subheader("Texas registered fleets")

    # Latest metrics
    last = df[df["date"] == latest_date]
    tesla = last[last["operator"] == "Tesla Robotaxi"]
    ops_total = last.groupby("operator")["operator_total"].first()
    c = st.columns(4)
    c[0].metric("Tesla total", int(ops_total.get("Tesla Robotaxi", 0)))
    c[1].metric("Cybercab", int(tesla.loc[tesla["model"] == "Cybercab", "count"].sum()))
    c[2].metric("Model Y", int(tesla.loc[tesla["model"] == "Model Y", "count"].sum()))
    c[3].metric("All operators", int(ops_total.sum()))
    st.caption(f"Latest data: {latest_date:%b %d, %Y}")
    if (last["quality"] == "carried_forward").any():
        st.caption("Model counts marked carried forward are the previous snapshot's counts. "
                   "The source had no usable model names that day, and the operator total was unchanged.")

    # Tesla over time
    st.subheader("Tesla fleet over time")
    t = df[df["operator"] == "Tesla Robotaxi"]
    tot = t.groupby("date", as_index=False)["operator_total"].first().rename(columns={"operator_total": "count"})
    tot["series"] = "Tesla total"
    models = t[t["model"].isin(["Model Y", "Cybercab"])][["date", "model", "count"]].rename(columns={"model": "series"})
    ts = pd.concat([tot, models]).sort_values("date")
    fig = px.line(ts, x="date", y="count", color="series", markers=True)
    fig.update_layout(yaxis_title="Registered vehicles", xaxis_title=None, legend_title=None, height=520)
    fig.update_yaxes(showgrid=False)
    fig.update_xaxes(showgrid=False)
    add_events(fig, latest_date)
    st.plotly_chart(fig, width="stretch")
    st.caption("Early points (Jul 30 – Oct 7) are approximate totals from third-party trackers; "
               "per-model counts start Oct 9. If a later snapshot has no usable model names and the "
               "operator total is unchanged, that day's model counts are the previous snapshot's.")

    # Operators
    st.subheader("Operator comparison")
    ops = df.groupby(["date", "operator"], as_index=False)["operator_total"].first()
    ops = ops[ops["operator"].isin(["Tesla Robotaxi", "Waymo", "Avride", "Zoox", "Nuro", "May Mobility"])]
    left, right = st.columns(2)
    bar = px.bar(ops[ops["date"] == latest_date].sort_values("operator_total"), x="operator_total", y="operator",
                 orientation="h", text="operator_total")
    bar.update_layout(xaxis_title="Vehicles", yaxis_title=None)
    bar.update_traces(marker_color=RED, textfont_color=TEXT)
    bar.update_yaxes(showgrid=False)
    bar.update_xaxes(showgrid=False)
    left.plotly_chart(bar, width="stretch")
    if ops["date"].nunique() > 1:
        ofig = px.line(ops, x="date", y="operator_total", color="operator", markers=True)
        ofig.update_layout(yaxis_title="Vehicles", xaxis_title=None)
        ofig.update_yaxes(showgrid=False)
        ofig.update_xaxes(showgrid=False)
        right.plotly_chart(ofig, width="stretch")
    else:
        right.info("Operator trend lines appear once more than one day of data is collected.")

    with st.expander("Latest model breakdown / raw data"):
        st.dataframe(last[["operator", "model", "count", "operator_total", "quality"]], hide_index=True)
        st.dataframe(df.sort_values("date", ascending=False), hide_index=True)

    if last["source"].astype(str).str.contains("TxMCCS VIN").any():
        st.caption("Per-model counts are VIN prefix counts from the TxDMV TxMCCS registry. "
                   "Each operator total is the fsddb fleet size, which matched that VIN census.")
elif picker_mode == "all":
    _render_all_cities(df, selected_cities)
else:
    _render_selected_fleet(selected_cities)

st.divider()
_render_city_section(df, pack, areas_doc, selected_cities if picker_mode == "cities" else [])


@st.cache_data(ttl=3600)
def load_meta(path: str, source_signature: tuple):
    _require_signature(source_signature)
    file = Path(path)
    if not file.exists():
        return {}
    try:
        return json.loads(file.read_text())
    except json.JSONDecodeError:
        return {}

@st.cache_data(ttl=3600)
def load_areas(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return read_areas(path)

@st.cache_data(ttl=3600)
def load_cpuc_doc(path: str, source_signature: tuple):
    _require_signature(source_signature)
    return read_cpuc(path)

meta = load_meta(str(META_PATH), file_signature(META_PATH))

st.divider()
st.subheader("Service areas")
st.caption("Cities where Waymo, Tesla, and Zoox publish a service boundary. "
           "These shapes are context for where vehicles operate. They are not vehicle counts.")
areas_doc = load_areas(str(AREAS_PATH), file_signature(AREAS_PATH))
if not areas_doc:
    st.info("Service-area file is not available yet. The daily collector stores data/service-areas.json.")
else:
    geojson, area_rows = feature_collection(areas_doc)
    map_cities = selected_cities if picker_mode == "cities" else []
    if map_cities:
        names = {city["city"] for city in map_cities}
        area_rows = [row for row in area_rows if row["city"] in names]
        keys = {row["key"] for row in area_rows}
        geojson = {
            "type": "FeatureCollection",
            "features": [feature for feature in geojson["features"] if feature["properties"]["key"] in keys],
        }
    if not area_rows:
        chosen = ", ".join(city["city"] for city in map_cities) or "this selection"
        st.info(f"No polygon is in the cached service-area file for {chosen}.")
        area_frame = pd.DataFrame(columns=["city", "provider", "key"])
    else:
        area_frame = pd.DataFrame(area_rows)
        if map_cities and len(map_cities) == 1:
            record = area_record(areas_doc, map_cities[0].get("service_area_key")) or {}
            if not record:
                matches = [area for area in areas_doc.get("areas") or [] if area.get("name") == map_cities[0]["city"]]
                record = matches[0] if matches else {}
            center = {"lat": float(record.get("centerLat") or 36.2), "lon": float(record.get("centerLng") or -96.5)}
            zoom = float(record.get("defaultZoom") or 8)
        elif map_cities:
            matched = [area for area in areas_doc.get("areas") or [] if area.get("name") in {c["city"] for c in map_cities} and area.get("centerLat")]
            if matched:
                center = {
                    "lat": sum(float(area["centerLat"]) for area in matched) / len(matched),
                    "lon": sum(float(area["centerLng"]) for area in matched) / len(matched),
                }
            else:
                center = {"lat": 36.2, "lon": -96.5}
            zoom = 4
        else:
            center = {"lat": 36.2, "lon": -96.5}
            zoom = 3.1
        map_args = dict(
            geojson=geojson, locations="key", featureidkey="properties.key", color="provider",
            hover_name="city", hover_data={"provider": True, "key": False, "test_region": False},
            color_discrete_map={"Waymo": "#4DA3FF", "Tesla": RED, "Zoox": "#B388FF"},
            opacity=0.62, zoom=zoom, center=center,
        )
        try:
            if hasattr(px, "choropleth_map"):
                area_fig = px.choropleth_map(area_frame, map_style="carto-darkmatter", **map_args)
            else:
                area_fig = px.choropleth_mapbox(area_frame, mapbox_style="carto-darkmatter", **map_args)
            area_fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=560, legend_title=None,
                                   paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(area_fig, width="stretch")
        except Exception as exc:
            st.info(f"Service-area map could not be drawn ({exc}).")
        st.dataframe(area_frame[["city", "provider"]], hide_index=True)
    areas_meta = meta.get("service_areas") or {}
    stamped = areas_meta.get("generated_at") or generated_at(areas_doc) or "unknown"
    fetched = areas_meta.get("fetched_at") or "not recorded"
    st.caption(f"Source: [Robotaxi-Tracker service-areas.json](https://github.com/Robotaxi-Tracker/robotaxi-service-areas). "
               f"File generated {stamped}. Cached by the daily collector {fetched}.")

st.divider()
st.subheader("California activity")
st.caption("Quarterly CPUC passenger-service reports, shown by month. "
           "Trips and vehicle miles are activity, lagged to the filing, not a fleet size. "
           "They are not added to the Texas vehicle totals.")
cpuc_doc = load_cpuc_doc(str(CPUC_PATH), file_signature(CPUC_PATH))
if not cpuc_doc:
    st.info("California activity file is not available yet. The daily collector stores data/cpuc_activity_monthly.json.")
else:
    monthly = pd.DataFrame(sum_activity(activity_rows(cpuc_doc), "period", "operator"))
    quarterly = pd.DataFrame(sum_activity(activity_rows(cpuc_doc), "quarter", "operator"))
    monthly["period"] = pd.to_datetime(monthly["period"])
    monthly = monthly.sort_values(["period", "operator"])
    quarterly = quarterly.sort_values(["quarter", "operator"])
    latest_quarter = quarterly["quarter"].max()
    quarter_rows = quarterly[quarterly["quarter"] == latest_quarter].sort_values("trips", ascending=False)
    cols = st.columns(max(1, len(quarter_rows)))
    for column, record in zip(cols, quarter_rows.itertuples()):
        column.metric(f"{record.operator} trips", f"{int(round(record.trips)):,}",
                      help="Passenger trips in this quarter. Not a vehicle count.")
    st.caption(f"{latest_quarter}. Separate CPUC programs for the same operator are summed. "
               "That adds drivered and driverless filings, which are different services.")
    left, right = st.columns(2)
    trips = px.line(monthly, x="period", y="trips", color="operator", markers=True)
    trips.update_layout(yaxis_title="Trips", xaxis_title=None, legend_title=None)
    trips.update_yaxes(showgrid=False)
    trips.update_xaxes(showgrid=False)
    left.plotly_chart(trips, width="stretch")
    miles = px.line(monthly, x="period", y="vmt", color="operator", markers=True)
    miles.update_layout(yaxis_title="Vehicle miles", xaxis_title=None, legend_title=None)
    miles.update_yaxes(showgrid=False)
    miles.update_xaxes(showgrid=False)
    right.plotly_chart(miles, width="stretch")
    table = quarterly.sort_values(["quarter", "operator"], ascending=[False, True]).copy()
    table["trips"] = table["trips"].round(0).astype(int)
    table["vmt"] = table["vmt"].round(0).astype(int)
    st.dataframe(table, hide_index=True)
    cpuc_meta = meta.get("cpuc_activity") or {}
    fetched = cpuc_meta.get("fetched_at") or "not recorded"
    st.caption("Source: California Public Utilities Commission AV Program quarterly deployment reports, "
               "monthly aggregate from [AV Observatory](https://av-observatory.com/data/cpuc_activity_monthly.json) "
               f"(public agency data, cited here). Cached by the daily collector {fetched}.")

st.divider()
st.caption("Texas counts are registered vehicles from the TxDMV TxMCCS list, with operator totals cross-checked "
           "against [fsddb.com](https://fsddb.com/robotaxi). Unofficial and not affiliated with Tesla, TxDMV, "
           "fsddb, the CPUC, or AV Observatory. Service areas and California trips are separate feeds.")
