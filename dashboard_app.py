from pathlib import Path
from io import BytesIO
from html import escape
import base64
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go



DASHBOARD_DIR = Path("data/processed/dashboard_ready")

FILES = {
    "country_year": DASHBOARD_DIR / "country_year_summary_v2_32.csv",
    "latest": DASHBOARD_DIR / "latest_complete_year_summary_v2_32.csv",
    "indicators": DASHBOARD_DIR / "indicator_dashboard_v2_32.csv",
    "dimensions": DASHBOARD_DIR / "dimension_dashboard_v2_32.csv",
    "sweden_ref": DASHBOARD_DIR / "baltic_vs_sweden_reference_v2_32.csv",
    "methodology": DASHBOARD_DIR / "methodology_indicator_reference_v2_32.csv",
    "validation": DASHBOARD_DIR / "validation_report_v2_32.csv",
    "manifest": DASHBOARD_DIR / "calculation_pipeline_manifest_v2_32.txt",

    "impact_overall": DASHBOARD_DIR / "v2_extension_impact_overall.csv",
    "impact_dimensions": DASHBOARD_DIR / "v2_extension_impact_dimensions.csv",
    "impact_latest": DASHBOARD_DIR / "v2_extension_impact_latest_complete_year.csv",

    "entsoe_price_daily": DASHBOARD_DIR / "entsoe_price_daily.csv",
    "entsoe_price_monthly": DASHBOARD_DIR / "entsoe_price_monthly.csv",
    "entsoe_price_yearly": DASHBOARD_DIR / "entsoe_price_yearly.csv",
    "entsoe_load_daily": DASHBOARD_DIR / "entsoe_load_daily.csv",
    "entsoe_load_monthly": DASHBOARD_DIR / "entsoe_load_monthly.csv",
    "entsoe_load_yearly": DASHBOARD_DIR / "entsoe_load_yearly.csv",
    "entsoe_system_metrics": DASHBOARD_DIR / "entsoe_system_metrics_yearly.csv",
    "entsoe_load_duration": DASHBOARD_DIR / "entsoe_load_duration_curve.csv",
}

PRIMARY_COUNTRIES = ["Latvia", "Estonia", "Lithuania"]


st.set_page_config(
    page_title="TRILEMMA v2 Dashboard",
    page_icon="⚡",
    layout="wide",
)

@st.cache_data
def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


@st.cache_data
def load_text(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def check_files() -> list[str]:
    missing = []
    for name, path in FILES.items():
        if not path.exists():
            missing.append(f"{name}: {path}")
    return missing


def fmt_score(value) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{float(value):.2f}"


def fmt_pct(value) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{float(value):.1f}%"


def make_csv_download(df: pd.DataFrame, filename: str, label: str) -> None:
    csv = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label=label,
        data=csv,
        file_name=filename,
        mime="text/csv",
        use_container_width=True,
    )


def get_latest_complete_year(latest_df: pd.DataFrame) -> int:
    if latest_df.empty:
        return 2024
    return int(latest_df["year"].max())


def status_badge(status: str) -> str:
    if status == "complete":
        return "Complete"
    if status == "partial_indicators":
        return "Partial indicators"
    if status == "partial_dimensions":
        return "Partial dimensions"
    return str(status)



def apply_visual_theme() -> None:
    """Apply a fixed WEC-style dark presentation theme."""
    px.defaults.template = "plotly_dark"
    px.defaults.color_discrete_sequence = [
        "#F59E0B",  # Latvia
        "#60A5FA",  # Estonia
        "#22C55E",  # Lithuania
        "#A78BFA",
        "#F472B6",
        "#34D399",
    ]

    st.markdown(
        """
        <style>
            :root {
                --wec-bg: #07111F;
                --wec-bg-2: #081523;
                --wec-surface: #0D1B2A;
                --wec-surface-2: #10243A;
                --wec-border: rgba(147, 197, 253, 0.18);
                --wec-border-strong: rgba(147, 197, 253, 0.32);
                --wec-text: #F3F7FB;
                --wec-muted: #AFC2D8;
                --wec-blue: #0E5BFF;
                --wec-green: #16C784;
                --wec-orange: #F59E0B;
                --wec-red: #F87171;
            }

            html, body, .stApp, [data-testid="stAppViewContainer"] {
                background: var(--wec-bg) !important;
                color: var(--wec-text) !important;
            }

            [data-testid="stAppViewContainer"] {
                background:
                    radial-gradient(circle at top right, rgba(22,199,132,0.10), transparent 24%),
                    radial-gradient(circle at top left, rgba(14,91,255,0.12), transparent 22%),
                    linear-gradient(180deg, #07111F 0%, #07111F 100%) !important;
            }

            [data-testid="stHeader"] {
                background: transparent !important;
            }

            [data-testid="stSidebar"] {
                background: #081523 !important;
                border-right: 1px solid var(--wec-border) !important;
            }

            [data-testid="stSidebar"] * {
                color: var(--wec-text) !important;
            }

            .block-container {
                padding-top: 0.8rem;
                padding-bottom: 2rem;
                max-width: 1480px;
            }

            .wec-hero {
                border: 1px solid rgba(73, 125, 191, 0.42);
                border-radius: 24px;
                padding: 1.25rem 1.45rem 1.45rem 1.45rem;
                margin-bottom: 1rem;
                background:
                    linear-gradient(90deg, rgba(14, 91, 255, 0.18) 0%, rgba(7, 17, 31, 0.98) 45%, rgba(22, 199, 132, 0.11) 100%);
                box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
            }

            .wec-logo-card {
                border: 1px solid var(--wec-border);
                border-radius: 22px;
                padding: 1rem;
                background: rgba(13, 27, 42, 0.96);
                min-height: 172px;
                height: 100%;
                display: flex;
                align-items: center;
                justify-content: center;
                overflow: hidden;
            }

            .wec-logo-img {
                width: 100%;
                max-height: 128px;
                object-fit: contain;
                display: block;
            }

            .wec-fallback-logo {
                color: var(--wec-text);
                font-weight: 800;
                line-height: 1.35;
                font-size: 0.95rem;
            }

            .wec-eyebrow {
                color: #6EA8FF;
                font-size: 0.82rem;
                font-weight: 800;
                letter-spacing: 0.12em;
                text-transform: uppercase;
                margin-bottom: 0.75rem;
            }

            .wec-title {
                color: var(--wec-text) !important;
                font-size: 3.0rem;
                line-height: 1.08;
                font-weight: 850;
                margin: 0 0 0.65rem 0;
            }

            .wec-subtitle {
                color: var(--wec-muted) !important;
                font-size: 1.05rem;
                line-height: 1.65;
                max-width: 1080px;
                margin: 0;
            }

            .wec-brandbar {
                display: flex;
                gap: 12px;
                align-items: center;
                margin-bottom: 0.85rem;
                flex-wrap: wrap;
            }

            .wec-brandtext {
                color: var(--wec-text) !important;
                font-size: 0.88rem;
                font-weight: 800;
                letter-spacing: 0.03em;
                border: 1px solid rgba(147, 197, 253, 0.20);
                background: rgba(147, 197, 253, 0.08);
                padding: 0.35rem 0.6rem;
                border-radius: 999px;
            }

            .wec-status {
                border-radius: 14px;
                padding: 0.9rem 1rem;
                margin-top: 0.6rem;
                margin-bottom: 1rem;
                font-weight: 650;
                border: 1px solid rgba(22, 199, 132, 0.20);
                background: rgba(22, 199, 132, 0.14);
                color: #7CF0BF !important;
            }

            .wec-status.warn {
                border: 1px solid rgba(245, 158, 11, 0.22);
                background: rgba(245, 158, 11, 0.13);
                color: #FFD089 !important;
            }

            .wec-status.error {
                border: 1px solid rgba(239, 68, 68, 0.24);
                background: rgba(239, 68, 68, 0.13);
                color: #FCA5A5 !important;
            }

            .wec-kpi-card {
                background: rgba(13, 27, 42, 0.98);
                border: 1px solid var(--wec-border);
                border-radius: 18px;
                padding: 1rem;
                min-height: 132px;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.16);
            }

            .wec-kpi-card.good { border-left: 6px solid var(--wec-green); }
            .wec-kpi-card.watch { border-left: 6px solid var(--wec-orange); }
            .wec-kpi-card.risk { border-left: 6px solid var(--wec-red); }
            .wec-kpi-card.neutral { border-left: 6px solid var(--wec-blue); }

            .wec-kpi-label {
                color: var(--wec-muted) !important;
                font-size: 0.78rem;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                font-weight: 800;
                margin-bottom: 0.4rem;
            }

            .wec-kpi-value {
                color: var(--wec-text) !important;
                font-size: 2rem;
                font-weight: 850;
                line-height: 1.12;
                margin-bottom: 0.35rem;
            }

            .wec-kpi-helper {
                color: #BFD1E3 !important;
                font-size: 0.92rem;
                line-height: 1.4;
            }

            .wec-finding {
                background: rgba(13, 27, 42, 0.96);
                border: 1px solid var(--wec-border);
                border-radius: 16px;
                padding: 0.95rem 1rem;
                margin-bottom: 0.75rem;
                color: var(--wec-text) !important;
                box-shadow: 0 8px 22px rgba(0, 0, 0, 0.12);
            }

            .wec-finding-num {
                display: inline-flex;
                width: 2rem;
                height: 2rem;
                border-radius: 999px;
                align-items: center;
                justify-content: center;
                margin-right: 0.7rem;
                background: rgba(14, 91, 255, 0.20);
                color: #9CC0FF !important;
                font-weight: 850;
            }

            div[data-testid="stMetric"] {
                background: rgba(13, 27, 42, 0.98) !important;
                border: 1px solid var(--wec-border) !important;
                border-radius: 16px !important;
                padding: 0.95rem 1rem !important;
                box-shadow: none !important;
            }

            div[data-testid="stMetric"] * {
                color: var(--wec-text) !important;
            }

            div[data-testid="stMetricLabel"],
            div[data-testid="stMetricLabel"] * {
                color: var(--wec-muted) !important;
                font-weight: 800 !important;
                text-transform: uppercase !important;
                letter-spacing: 0.04em !important;
            }

            div[data-testid="stMetricDelta"],
            div[data-testid="stMetricDelta"] * {
                color: #8FD8B6 !important;
            }

            .stTabs [data-baseweb="tab-list"] {
                gap: 0.4rem;
                border-bottom: 1px solid rgba(255,255,255,0.10);
            }

            .stTabs [data-baseweb="tab"] {
                color: var(--wec-muted) !important;
                border-radius: 10px 10px 0 0;
                padding-left: 0.4rem;
                padding-right: 0.4rem;
                font-weight: 750;
            }

            .stTabs [aria-selected="true"] {
                color: var(--wec-text) !important;
                border-bottom: 2px solid var(--wec-blue) !important;
            }

            [data-testid="stMarkdownContainer"],
            [data-testid="stMarkdownContainer"] p,
            [data-testid="stMarkdownContainer"] li,
            [data-testid="stMarkdownContainer"] span {
                color: var(--wec-text);
            }

            h1, h2, h3, h4, h5, h6 {
                color: var(--wec-text) !important;
            }

            .stDataFrame, .stExpander {
                background: transparent !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def image_file_to_data_uri(path: Path) -> str:
    """Convert a local image file to a data URI for stable HTML rendering."""
    if not path.exists():
        return ""

    suffix = path.suffix.lower().lstrip(".")
    if suffix in {"jpg", "jpeg"}:
        mime_type = "image/jpeg"
    elif suffix == "webp":
        mime_type = "image/webp"
    else:
        mime_type = "image/png"

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def image_to_base64(path: Path) -> str:
    if not path.exists():
        return ""

    return base64.b64encode(path.read_bytes()).decode("utf-8")


def image_to_base64(path: Path) -> str:
    if not path.exists():
        return ""
    return base64.b64encode(path.read_bytes()).decode("utf-8")


def render_dashboard_header() -> None:
    logo_path = Path("assets/WEC_NELL_TRILEMMA.png")
    logo_base64 = image_to_base64(logo_path)

    if logo_base64:
        logo_part = (
            '<img src="data:image/png;base64,'
            + logo_base64
            + '" style="width: 330px; max-width: 100%; height: auto; display: block;" />'
        )
    else:
        logo_part = (
            '<div style="color:#F3F7FB;font-weight:800;line-height:1.35;">'
            'World Energy Council Latvia<br>'
            'Future Energy Leaders<br>'
            'Trilemma Group'
            '</div>'
        )

    html = (
        '<div style="'
        'border:1px solid rgba(73,125,191,0.35);'
        'border-radius:24px;'
        'padding:1.35rem 1.55rem;'
        'margin-bottom:1rem;'
        'background:linear-gradient(90deg, rgba(14,91,255,0.14) 0%, rgba(7,17,31,0.98) 45%, rgba(22,199,132,0.10) 100%);'
        'box-shadow:0 8px 28px rgba(0,0,0,0.18);'
        '">'
        '<div style="display:flex;align-items:center;gap:2rem;flex-wrap:wrap;">'
        '<div style="flex:0 0 340px;max-width:340px;">'
        + logo_part +
        '</div>'
        '<div style="flex:1 1 620px;min-width:420px;">'
        '<div style="color:#3B82F6;font-size:0.82rem;font-weight:800;letter-spacing:0.12em;text-transform:uppercase;margin-bottom:0.75rem;">'
        'TRILEMMA V2 · 32-INDICATOR ANALYTICAL MODEL'
        '</div>'
        '<div style="display:flex;gap:0.55rem;flex-wrap:wrap;margin-bottom:0.9rem;">'
        '<span style="border:1px solid rgba(147,197,253,0.28);border-radius:999px;padding:0.35rem 0.75rem;color:#F3F7FB;font-weight:700;font-size:0.88rem;background:rgba(14,91,255,0.14);">World Energy Council Latvia</span>'
        '<span style="border:1px solid rgba(147,197,253,0.28);border-radius:999px;padding:0.35rem 0.75rem;color:#F3F7FB;font-weight:700;font-size:0.88rem;background:rgba(14,91,255,0.14);">Future Energy Leaders</span>'
        '<span style="border:1px solid rgba(147,197,253,0.28);border-radius:999px;padding:0.35rem 0.75rem;color:#F3F7FB;font-weight:700;font-size:0.88rem;background:rgba(14,91,255,0.14);">Trilemma Group</span>'
        '</div>'
        '<div style="color:#F3F7FB;font-size:2.75rem;line-height:1.08;font-weight:800;margin-bottom:0.75rem;">'
        'Baltic Energy Trilemma Dashboard'
        '</div>'
        '<div style="color:#BFD1E3;font-size:1.03rem;line-height:1.65;max-width:980px;">'
        'Strategic analytical view of Latvia, Estonia and Lithuania across the three core trilemma dimensions — '
        'energy security, energy equity and environmental sustainability — with an additional fourth model dimension '
        'for country context, innovation and resilience. The dashboard combines validated TRILEMMA v2 results with '
        'ENTSO-E system-monitor context.'
        '</div>'
        '</div>'
        '</div>'
        '</div>'
    )

    st.markdown(html, unsafe_allow_html=True)

def kpi_tone(value, good_threshold: float = 75.0, watch_threshold: float = 60.0) -> str:
    if pd.isna(value):
        return "neutral"

    value = float(value)

    if value >= good_threshold:
        return "good"
    if value >= watch_threshold:
        return "watch"
    return "risk"


def coverage_tone(value) -> str:
    if pd.isna(value):
        return "neutral"

    value = float(value)

    if value >= 95:
        return "good"
    if value >= 80:
        return "watch"
    return "risk"


def render_kpi_card(label: str, value: str, helper: str = "", tone: str = "neutral") -> None:
    st.markdown(
        f"""
        <div class="wec-kpi-card {escape(tone)}">
            <div class="wec-kpi-label">{escape(str(label))}</div>
            <div class="wec-kpi-value">{escape(str(value))}</div>
            <div class="wec-kpi-helper">{escape(str(helper))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_executive_kpis(
    latest_complete_year: int,
    baltic_average: float,
    leader: pd.Series,
    latvia_row: pd.Series,
    validation_failed: int,
) -> None:
    latvia_score = latvia_row.get("overall_score", pd.NA)
    latvia_rank = latvia_row.get("overall_rank", pd.NA)
    latvia_coverage = latvia_row.get("indicator_coverage_pct", pd.NA)
    latvia_gap_average = latvia_row.get("gap_to_baltic_average", pd.NA)

    if pd.notna(latvia_gap_average):
        gap_text = f"{float(latvia_gap_average):+.2f} vs Baltic average"
    else:
        gap_text = "No Baltic-average gap available"

    validation_value = "PASS" if validation_failed == 0 else "CHECK"
    validation_helper = (
        "All dashboard-ready validation checks passed."
        if validation_failed == 0
        else f"{validation_failed} validation checks failed."
    )
    validation_tone = "good" if validation_failed == 0 else "risk"

    cols = st.columns(5)

    with cols[0]:
        render_kpi_card(
            "Latest complete year",
            str(latest_complete_year),
            "Main presentation year for complete Baltic comparison.",
            "good",
        )

    with cols[1]:
        render_kpi_card(
            "Baltic average",
            fmt_score(baltic_average),
            "Mean overall TRILEMMA v2 score for Latvia, Estonia and Lithuania.",
            kpi_tone(baltic_average),
        )

    with cols[2]:
        render_kpi_card(
            "Baltic leader",
            str(leader.get("country", "n/a")),
            f"{fmt_score(leader.get('overall_score', pd.NA))} points.",
            kpi_tone(leader.get("overall_score", pd.NA)),
        )

    with cols[3]:
        render_kpi_card(
            "Latvia score",
            f"{fmt_score(latvia_score)}",
            f"Rank {int(latvia_rank) if pd.notna(latvia_rank) else 'n/a'} · {gap_text}",
            kpi_tone(latvia_score),
        )

    with cols[4]:
        render_kpi_card(
            "Validation",
            validation_value,
            validation_helper,
            validation_tone,
        )

    st.caption(
        f"Latvia indicator coverage in the latest complete year: {fmt_pct(latvia_coverage)}."
    )


def build_executive_takeaway(
    latest_complete_year: int,
    leader: pd.Series,
    latvia_row: pd.Series,
    baltic_average: float,
) -> str:
    latvia_score = latvia_row.get("overall_score", pd.NA)
    latvia_rank = latvia_row.get("overall_rank", pd.NA)
    gap_to_best = latvia_row.get("gap_to_baltic_best", pd.NA)

    if pd.notna(latvia_score):
        latvia_score_text = fmt_score(latvia_score)
    else:
        latvia_score_text = "n/a"

    if pd.notna(gap_to_best):
        gap_text = f"{abs(float(gap_to_best)):.2f} points from the best Baltic result"
    else:
        gap_text = "with no best-Baltic gap available"

    return (
        f"<div class='takeaway-box'><strong>Executive interpretation.</strong> "
        f"In {latest_complete_year}, {escape(str(leader.get('country', 'n/a')))} leads the Baltic comparison "
        f"with {fmt_score(leader.get('overall_score', pd.NA))} points. Latvia scores "
        f"{latvia_score_text}, ranks {int(latvia_rank) if pd.notna(latvia_rank) else 'n/a'}, "
        f"and is {gap_text}. The Baltic average is {fmt_score(baltic_average)}. "
        f"This makes the dashboard suitable for presentation as a compact policy-performance snapshot, "
        f"while detailed interpretation should still use the dimension and indicator tabs.</div>"
    )


def render_dashboard_status_notice(
    selected_year: int,
    latest_complete_year: int,
    validation_failed: int,
    complete_years: list[int],
) -> None:
    if validation_failed > 0:
        st.markdown(
            f"<div class='wec-status error'>Dashboard status: validation requires attention. Failed checks: {validation_failed}.</div>",
            unsafe_allow_html=True,
        )
        return

    if selected_year == latest_complete_year:
        st.markdown(
            f"<div class='wec-status'>Dashboard status: presentation-ready. {selected_year} is the latest complete Baltic comparison year and validation passed.</div>",
            unsafe_allow_html=True,
        )
    elif selected_year in complete_years:
        st.markdown(
            f"<div class='wec-status'>Dashboard status: complete historical comparison for {selected_year}. Latest complete year remains {latest_complete_year}.</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<div class='wec-status warn'>Dashboard status: {selected_year} is not a complete Baltic comparison year. Use it for context, not as the main presentation year.</div>",
            unsafe_allow_html=True,
        )


def render_numbered_findings(findings: list[str]) -> None:
    for index, finding in enumerate(findings, start=1):
        st.markdown(
            f"""
            <div class="wec-finding">
                <span class="wec-finding-num">{index}</span>
                {escape(str(finding))}
            </div>
            """,
            unsafe_allow_html=True,
        )


def build_latest_year_interpretation(latest_sorted: pd.DataFrame) -> str:
    leader = latest_sorted.sort_values("overall_rank").iloc[0]
    latvia = latest_sorted[latest_sorted["country"] == "Latvia"].iloc[0]
    baltic_average = latvia["baltic_average_overall_score"]

    latvia_gap_average = latvia["gap_to_baltic_average"]
    latvia_gap_best = latvia["gap_to_baltic_best"]

    if latvia_gap_average >= 0:
        average_text = f"Latvia is {abs(latvia_gap_average):.2f} points above the Baltic average."
    else:
        average_text = f"Latvia is {abs(latvia_gap_average):.2f} points below the Baltic average."

    return (
        f"In {int(latvia['year'])}, {leader['country']} is the leading Baltic country "
        f"with a TRILEMMA v2 score of {leader['overall_score']:.2f}. "
        f"Latvia ranks {int(latvia['overall_rank'])} with {latvia['overall_score']:.2f} points. "
        f"The Baltic average is {baltic_average:.2f}. {average_text} "
        f"The gap between Latvia and the best Baltic result is {abs(latvia_gap_best):.2f} points."
    )


def add_baltic_average_line(fig, average_value: float) -> None:
    fig.add_hline(
        y=average_value,
        line_dash="dash",
        annotation_text=f"Baltic average: {average_value:.2f}",
        annotation_position="top left",
    )

TRILEMMA_DIMENSION_MAP = {
    "A": "Energy security",
    "B": "Energy equity",
    "C": "Environmental sustainability",
    "D": "Innovation and resilience",
}


def get_trilemma_triangle_scores(
    dimension_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> pd.DataFrame:
    data = dimension_data[
        (dimension_data["country"] == selected_country)
        & (dimension_data["year"] == selected_year)
    ].copy()

    if data.empty:
        return pd.DataFrame(columns=["dimension", "label", "score"])

    data["dimension"] = data["dimension"].astype(str).str.strip().str.upper()
    data["dimension_score"] = pd.to_numeric(data["dimension_score"], errors="coerce")

    rows = []

    for code in ["A", "B", "C"]:
        match = data[data["dimension"] == code]

        if not match.empty:
            row = match.iloc[0]
            label = row.get("dimension_name", TRILEMMA_DIMENSION_MAP[code])

            if pd.isna(label) or str(label).strip() == "":
                label = TRILEMMA_DIMENSION_MAP[code]

            rows.append(
                {
                    "dimension": code,
                    "label": str(label),
                    "score": float(row["dimension_score"]) if pd.notna(row["dimension_score"]) else 0.0,
                }
            )
        else:
            rows.append(
                {
                    "dimension": code,
                    "label": TRILEMMA_DIMENSION_MAP[code],
                    "score": 0.0,
                }
            )

    return pd.DataFrame(rows)


def get_fourth_dimension_score(
    dimension_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> tuple[str, float | None]:
    data = dimension_data[
        (dimension_data["country"] == selected_country)
        & (dimension_data["year"] == selected_year)
    ].copy()

    if data.empty:
        return "Innovation and resilience", None

    data["dimension"] = data["dimension"].astype(str).str.strip().str.upper()
    data["dimension_score"] = pd.to_numeric(data["dimension_score"], errors="coerce")

    match = data[data["dimension"] == "D"]

    if match.empty:
        return "Innovation and resilience", None

    row = match.iloc[0]
    label = row.get("dimension_name", "Innovation and resilience")

    if pd.isna(label) or str(label).strip() == "":
        label = "Innovation and resilience"

    score = row.get("dimension_score", pd.NA)

    if pd.isna(score):
        return str(label), None

    return str(label), float(score)


def build_trilemma_triangle_figure(
    dimension_data: pd.DataFrame,
    country_year_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> tuple[go.Figure, pd.DataFrame]:
    triangle_scores = get_trilemma_triangle_scores(
        dimension_data=dimension_data,
        selected_country=selected_country,
        selected_year=selected_year,
    )

    labels = triangle_scores["label"].tolist()
    scores = triangle_scores["score"].tolist()

    if len(labels) < 3:
        fig = go.Figure()
        fig.update_layout(
            title=f"TRILEMMA triangle — {selected_country}, {selected_year}",
            height=500,
        )
        return fig, triangle_scores

    theta = labels + [labels[0]]
    r = scores + [scores[0]]

    text_values = [f"{score:.2f}" for score in scores] + [f"{scores[0]:.2f}"]

    selected_overall = country_year_data[
        (country_year_data["country"] == selected_country)
        & (country_year_data["year"] == selected_year)
    ].copy()

    overall_score = None
    if not selected_overall.empty:
        overall_score = pd.to_numeric(
            selected_overall.iloc[0].get("overall_score"),
            errors="coerce",
        )

    fig = go.Figure()

    fig.add_trace(
        go.Scatterpolar(
            r=r,
            theta=theta,
            fill="toself",
            mode="lines+markers+text",
            text=text_values,
            textposition="top center",
            line=dict(color="#3B82F6", width=4),
            marker=dict(size=10, color="#60A5FA"),
            fillcolor="rgba(59, 130, 246, 0.30)",
            name=selected_country,
        )
    )

    fig.update_layout(
        title=f"TRILEMMA triangle — {selected_country}, {selected_year}",
        height=520,
        showlegend=False,
        margin=dict(l=40, r=40, t=70, b=40),
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                tickmode="array",
                tickvals=[20, 40, 60, 80, 100],
                gridcolor="rgba(255,255,255,0.15)",
                linecolor="rgba(255,255,255,0.20)",
            ),
            angularaxis=dict(
                gridcolor="rgba(255,255,255,0.10)",
                linecolor="rgba(255,255,255,0.20)",
            ),
        ),
    )

    if overall_score is not None and pd.notna(overall_score):
        fig.add_annotation(
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            text=f"Overall score<br><b>{float(overall_score):.2f}</b>",
            showarrow=False,
            font=dict(size=18),
        )

    return fig, triangle_scores




def build_trilemma_triangle_comparison_figure(
    dimension_data: pd.DataFrame,
    country_year_data: pd.DataFrame,
    countries: list[str],
    selected_year: int,
) -> tuple[go.Figure, pd.DataFrame]:
    """Build one polar triangle for one or multiple Baltic countries."""
    palette = {
        "Latvia": "#2563EB",
        "Estonia": "#059669",
        "Lithuania": "#F59E0B",
    }

    comparison_rows = []
    fig = go.Figure()

    for country in countries:
        triangle_scores = get_trilemma_triangle_scores(
            dimension_data=dimension_data,
            selected_country=country,
            selected_year=selected_year,
        )

        if triangle_scores.empty:
            continue

        labels = triangle_scores["label"].tolist()
        scores = triangle_scores["score"].tolist()

        if len(labels) < 3:
            continue

        d_label, d_score = get_fourth_dimension_score(
            dimension_data=dimension_data,
            selected_country=country,
            selected_year=selected_year,
        )

        selected_overall = country_year_data[
            (country_year_data["country"] == country)
            & (country_year_data["year"] == selected_year)
        ].copy()

        overall_score = pd.NA
        overall_rank = pd.NA
        if not selected_overall.empty:
            overall_score = pd.to_numeric(
                selected_overall.iloc[0].get("overall_score"),
                errors="coerce",
            )
            overall_rank = selected_overall.iloc[0].get("overall_rank")

        for _, row in triangle_scores.iterrows():
            comparison_rows.append(
                {
                    "country": country,
                    "year": selected_year,
                    "dimension": row["dimension"],
                    "dimension_name": row["label"],
                    "dimension_score": row["score"],
                    "overall_score": overall_score,
                    "overall_rank": overall_rank,
                }
            )

        comparison_rows.append(
            {
                "country": country,
                "year": selected_year,
                "dimension": "D",
                "dimension_name": d_label,
                "dimension_score": d_score,
                "overall_score": overall_score,
                "overall_rank": overall_rank,
            }
        )

        theta = labels + [labels[0]]
        r = scores + [scores[0]]
        color = palette.get(country, "#7C3AED")

        fig.add_trace(
            go.Scatterpolar(
                r=r,
                theta=theta,
                fill="toself" if len(countries) == 1 else None,
                mode="lines+markers+text" if len(countries) == 1 else "lines+markers",
                text=[f"{score:.2f}" for score in scores] + [f"{scores[0]:.2f}"],
                textposition="top center",
                line=dict(color=color, width=4 if len(countries) == 1 else 3),
                marker=dict(size=9, color=color),
                fillcolor="rgba(37, 99, 235, 0.24)" if len(countries) == 1 else None,
                name=(
                    f"{country} · {float(overall_score):.2f}"
                    if pd.notna(overall_score)
                    else country
                ),
            )
        )

    comparison_table = pd.DataFrame(comparison_rows)

    fig.update_layout(
        title=f"TRILEMMA triangle comparison, {selected_year}",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#F3F7FB"),
        height=540,
        showlegend=True,
        margin=dict(l=40, r=40, t=70, b=40),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.18,
            xanchor="center",
            x=0.5,
        ),
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                tickmode="array",
                tickvals=[20, 40, 60, 80, 100],
                gridcolor="rgba(148, 163, 184, 0.35)",
                linecolor="rgba(148, 163, 184, 0.35)",
            ),
            angularaxis=dict(
                gridcolor="rgba(148, 163, 184, 0.22)",
                linecolor="rgba(148, 163, 184, 0.35)",
            ),
        ),
    )

    if len(countries) == 1 and not comparison_table.empty:
        overall_values = comparison_table["overall_score"].dropna()
        if not overall_values.empty:
            fig.add_annotation(
                x=0.5,
                y=0.5,
                xref="paper",
                yref="paper",
                text=f"Overall score<br><b>{float(overall_values.iloc[0]):.2f}</b>",
                showarrow=False,
                font=dict(size=18),
            )

    return fig, comparison_table


def build_trilemma_score_matrix(comparison_table: pd.DataFrame) -> pd.DataFrame:
    if comparison_table.empty:
        return pd.DataFrame()

    output = comparison_table.pivot_table(
        index=["country", "overall_score", "overall_rank"],
        columns="dimension_name",
        values="dimension_score",
        aggfunc="first",
    ).reset_index()

    numeric_columns = output.select_dtypes(include="number").columns
    for column in numeric_columns:
        output[column] = output[column].round(2)

    return output.sort_values("overall_rank")

def build_trilemma_triangle_summary_text(
    triangle_scores: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> str:
    if triangle_scores.empty:
        return f"No trilemma dimension scores are available for {selected_country} in {selected_year}."

    valid = triangle_scores.copy()
    valid["score"] = pd.to_numeric(valid["score"], errors="coerce")
    valid = valid[valid["score"].notna()].copy()

    if valid.empty:
        return f"No valid trilemma dimension scores are available for {selected_country} in {selected_year}."

    strongest = valid.sort_values("score", ascending=False).iloc[0]
    weakest = valid.sort_values("score", ascending=True).iloc[0]

    return (
        f"In {selected_year}, {selected_country}'s trilemma profile is strongest in "
        f"{strongest['label']} ({strongest['score']:.2f}) and weakest in "
        f"{weakest['label']} ({weakest['score']:.2f}). "
        f"The triangle visual summarizes the three core trilemma dimensions directly from the calculated model outputs."
    )

def hex_to_rgba(hex_color: str, alpha: float) -> str:
    hex_color = hex_color.lstrip("#")
    if len(hex_color) != 6:
        return f"rgba(255,255,255,{alpha})"

    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def build_multi_country_triangle_figure(
    dimension_data: pd.DataFrame,
    country_year_data: pd.DataFrame,
    selected_year: int,
    countries: list[str],
) -> go.Figure:
    colors = {
        "Latvia": "#F59E0B",
        "Estonia": "#60A5FA",
        "Lithuania": "#22C55E",
    }

    fig = go.Figure()

    for country in countries:
        triangle_scores = get_trilemma_triangle_scores(
            dimension_data=dimension_data,
            selected_country=country,
            selected_year=selected_year,
        )

        if triangle_scores.empty:
            continue

        labels = triangle_scores["label"].tolist()
        scores = triangle_scores["score"].tolist()

        theta = labels + [labels[0]]
        r = scores + [scores[0]]

        color = colors.get(country, "#FFFFFF")

        fig.add_trace(
            go.Scatterpolar(
                r=r,
                theta=theta,
                fill="toself",
                mode="lines+markers",
                name=country,
                line=dict(color=color, width=3),
                marker=dict(size=8, color=color),
                fillcolor=hex_to_rgba(color, 0.16),
                opacity=1.0,
            )
        )

    fig.update_layout(
        title=f"TRILEMMA triangle comparison — Baltic countries, {selected_year}",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=560,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.08,
            xanchor="left",
            x=0,
            font=dict(color="#F3F7FB"),
        ),
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                tickmode="array",
                tickvals=[20, 40, 60, 80, 100],
                tickfont=dict(color="#DDE7F2"),
                gridcolor="rgba(255,255,255,0.12)",
                linecolor="rgba(255,255,255,0.14)",
            ),
            angularaxis=dict(
                tickfont=dict(color="#F3F7FB", size=14),
                gridcolor="rgba(255,255,255,0.08)",
                linecolor="rgba(255,255,255,0.14)",
            ),
        ),
    )

    return fig


def build_triangle_compare_table(
    dimension_data: pd.DataFrame,
    country_year_data: pd.DataFrame,
    selected_year: int,
) -> pd.DataFrame:
    rows = []

    for country in PRIMARY_COUNTRIES:
        triangle_scores = get_trilemma_triangle_scores(
            dimension_data=dimension_data,
            selected_country=country,
            selected_year=selected_year,
        )

        score_map = {
            row["dimension"]: row["score"]
            for _, row in triangle_scores.iterrows()
        }

        overall_row = country_year_data[
            (country_year_data["country"] == country)
            & (country_year_data["year"] == selected_year)
        ]

        overall_score = pd.NA
        overall_rank = pd.NA

        if not overall_row.empty:
            overall_score = overall_row.iloc[0].get("overall_score", pd.NA)
            overall_rank = overall_row.iloc[0].get("overall_rank", pd.NA)

        d_label, d_score = get_fourth_dimension_score(
            dimension_data=dimension_data,
            selected_country=country,
            selected_year=selected_year,
        )

        rows.append(
            {
                "country": country,
                "overall_score": overall_score,
                "overall_rank": overall_rank,
                "Energy security": score_map.get("A", pd.NA),
                "Energy equity": score_map.get("B", pd.NA),
                "Environmental sustainability": score_map.get("C", pd.NA),
                d_label: d_score,
            }
        )

    output = pd.DataFrame(rows)

    numeric_cols = [col for col in output.columns if col not in ["country"]]
    for col in numeric_cols:
        output[col] = pd.to_numeric(output[col], errors="coerce")

    return output.sort_values("overall_rank")

def build_dimension_summary_text(
    dimension_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> str:
    data = dimension_data.copy()

    country_data = data[
        (data["country"] == selected_country)
        & (data["year"] == selected_year)
    ].copy()

    if country_data.empty:
        return f"No dimension scores are available for {selected_country} in {selected_year}."

    country_data["dimension_score"] = pd.to_numeric(
        country_data["dimension_score"],
        errors="coerce",
    )

    country_data["gap_to_baltic_average_dimension"] = pd.to_numeric(
        country_data["gap_to_baltic_average_dimension"],
        errors="coerce",
    )

    country_data["gap_to_best_baltic_dimension"] = pd.to_numeric(
        country_data["gap_to_best_baltic_dimension"],
        errors="coerce",
    )

    valid = country_data[country_data["dimension_score"].notna()].copy()

    if valid.empty:
        return f"No valid dimension scores are available for {selected_country} in {selected_year}."

    strongest = valid.sort_values("dimension_score", ascending=False).iloc[0]
    weakest = valid.sort_values("dimension_score", ascending=True).iloc[0]
    largest_gap = valid.sort_values(
        "gap_to_best_baltic_dimension",
        ascending=True,
    ).iloc[0]

    above_average_count = int((valid["gap_to_baltic_average_dimension"] > 0).sum())
    below_average_count = int((valid["gap_to_baltic_average_dimension"] < 0).sum())

    return (
        f"In {selected_year}, {selected_country}'s strongest dimension is "
        f"{strongest['dimension_name']} with a score of {strongest['dimension_score']:.2f}. "
        f"The weakest dimension is {weakest['dimension_name']} with a score of "
        f"{weakest['dimension_score']:.2f}. "
        f"{selected_country} is above the Baltic average in {above_average_count} dimensions "
        f"and below the Baltic average in {below_average_count} dimensions. "
        f"The largest gap to the best Baltic result is in "
        f"{largest_gap['dimension_name']}."
    )


def build_dimension_leader_table(
    dimension_data: pd.DataFrame,
    selected_year: int,
) -> pd.DataFrame:
    data = dimension_data[
        (dimension_data["year"] == selected_year)
        & (dimension_data["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    data["dimension_score"] = pd.to_numeric(
        data["dimension_score"],
        errors="coerce",
    )

    leaders = (
        data.sort_values(
            ["dimension", "dimension_score"],
            ascending=[True, False],
        )
        .groupby("dimension", as_index=False)
        .head(1)
        .copy()
    )

    leaders = leaders[
        [
            "dimension",
            "dimension_name",
            "country",
            "dimension_score",
            "baltic_average_dimension_score",
            "baltic_max_dimension_score",
            "baltic_min_dimension_score",
        ]
    ].rename(
        columns={
            "country": "best_baltic_country",
            "dimension_score": "best_baltic_dimension_score",
        }
    )

    return leaders.sort_values("dimension")


def build_selected_country_dimension_table(
    dimension_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> pd.DataFrame:
    data = dimension_data[
        (dimension_data["country"] == selected_country)
        & (dimension_data["year"] == selected_year)
    ].copy()

    data["dimension_score"] = pd.to_numeric(
        data["dimension_score"],
        errors="coerce",
    )

    return data[
        [
            "dimension",
            "dimension_name",
            "dimension_score",
            "dimension_rank",
            "baltic_average_dimension_score",
            "gap_to_baltic_average_dimension",
            "gap_to_best_baltic_dimension",
            "dimension_coverage_pct",
            "score_status",
        ]
    ].sort_values("dimension")

def build_latvia_diagnostic_tables(latvia_table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data = latvia_table.copy()

    data["Latvia_score"] = pd.to_numeric(data["Latvia_score"], errors="coerce")
    data["Latvia_gap_to_baltic_average_score"] = pd.to_numeric(
        data["Latvia_gap_to_baltic_average_score"],
        errors="coerce",
    )
    data["Latvia_gap_to_best_baltic_score"] = pd.to_numeric(
        data["Latvia_gap_to_best_baltic_score"],
        errors="coerce",
    )

    strengths = (
        data[data["Latvia_score"].notna()]
        .sort_values("Latvia_score", ascending=False)
        .head(7)
        .copy()
    )

    weaknesses = (
        data[data["Latvia_score"].notna()]
        .sort_values("Latvia_score", ascending=True)
        .head(7)
        .copy()
    )

    biggest_gaps = (
        data[data["Latvia_gap_to_best_baltic_score"].notna()]
        .sort_values("Latvia_gap_to_best_baltic_score", ascending=True)
        .head(7)
        .copy()
    )

    return strengths, weaknesses, biggest_gaps


def build_latvia_summary_text(latvia_table: pd.DataFrame, selected_year: int) -> str:
    data = latvia_table.copy()

    data["Latvia_score"] = pd.to_numeric(data["Latvia_score"], errors="coerce")
    data["Latvia_gap_to_baltic_average_score"] = pd.to_numeric(
        data["Latvia_gap_to_baltic_average_score"],
        errors="coerce",
    )
    data["Latvia_gap_to_best_baltic_score"] = pd.to_numeric(
        data["Latvia_gap_to_best_baltic_score"],
        errors="coerce",
    )

    def build_dimension_summary_text(
            dimension_data: pd.DataFrame,
            selected_country: str,
            selected_year: int,
    ) -> str:
        data = dimension_data.copy()

        country_data = data[
            (data["country"] == selected_country)
            & (data["year"] == selected_year)
            ].copy()

        if country_data.empty:
            return f"No dimension scores are available for {selected_country} in {selected_year}."

        country_data["dimension_score"] = pd.to_numeric(
            country_data["dimension_score"],
            errors="coerce",
        )

        country_data["gap_to_baltic_average_dimension"] = pd.to_numeric(
            country_data["gap_to_baltic_average_dimension"],
            errors="coerce",
        )

        country_data["gap_to_best_baltic_dimension"] = pd.to_numeric(
            country_data["gap_to_best_baltic_dimension"],
            errors="coerce",
        )

        valid = country_data[country_data["dimension_score"].notna()].copy()

        if valid.empty:
            return f"No valid dimension scores are available for {selected_country} in {selected_year}."

        strongest = valid.sort_values("dimension_score", ascending=False).iloc[0]
        weakest = valid.sort_values("dimension_score", ascending=True).iloc[0]
        largest_gap = valid.sort_values("gap_to_best_baltic_dimension", ascending=True).iloc[0]

        above_average_count = int((valid["gap_to_baltic_average_dimension"] > 0).sum())
        below_average_count = int((valid["gap_to_baltic_average_dimension"] < 0).sum())

        return (
            f"In {selected_year}, {selected_country}'s strongest dimension is "
            f"{strongest['dimension_name']} with a score of {strongest['dimension_score']:.2f}. "
            f"The weakest dimension is {weakest['dimension_name']} with a score of "
            f"{weakest['dimension_score']:.2f}. "
            f"{selected_country} is above the Baltic average in {above_average_count} dimensions "
            f"and below the Baltic average in {below_average_count} dimensions. "
            f"The largest gap to the best Baltic result is in "
            f"{largest_gap['dimension_name']}."
        )

    def build_dimension_leader_table(dimension_data: pd.DataFrame, selected_year: int) -> pd.DataFrame:
        data = dimension_data[
            (dimension_data["year"] == selected_year)
            & (dimension_data["country"].isin(PRIMARY_COUNTRIES))
            ].copy()

        data["dimension_score"] = pd.to_numeric(data["dimension_score"], errors="coerce")

        leaders = (
            data.sort_values(["dimension", "dimension_score"], ascending=[True, False])
            .groupby("dimension", as_index=False)
            .head(1)
            .copy()
        )

        leaders = leaders[
            [
                "dimension",
                "dimension_name",
                "country",
                "dimension_score",
                "baltic_average_dimension_score",
                "baltic_max_dimension_score",
                "baltic_min_dimension_score",
            ]
        ].rename(
            columns={
                "country": "best_baltic_country",
                "dimension_score": "best_baltic_dimension_score",
            }
        )

        return leaders.sort_values("dimension")

    def build_selected_country_dimension_table(
            dimension_data: pd.DataFrame,
            selected_country: str,
            selected_year: int,
    ) -> pd.DataFrame:
        data = dimension_data[
            (dimension_data["country"] == selected_country)
            & (dimension_data["year"] == selected_year)
            ].copy()

        data["dimension_score"] = pd.to_numeric(data["dimension_score"], errors="coerce")

        return data[
            [
                "dimension",
                "dimension_name",
                "dimension_score",
                "dimension_rank",
                "baltic_average_dimension_score",
                "gap_to_baltic_average_dimension",
                "gap_to_best_baltic_dimension",
                "dimension_coverage_pct",
                "score_status",
            ]
        ].sort_values("dimension")

    valid = data[data["Latvia_score"].notna()].copy()

    if valid.empty:
        return f"No Latvia indicator scores are available for {selected_year}."

    best = valid.sort_values("Latvia_score", ascending=False).iloc[0]
    weakest = valid.sort_values("Latvia_score", ascending=True).iloc[0]
    largest_gap = valid.sort_values("Latvia_gap_to_best_baltic_score", ascending=True).iloc[0]

    above_average_count = int((valid["Latvia_gap_to_baltic_average_score"] > 0).sum())
    below_average_count = int((valid["Latvia_gap_to_baltic_average_score"] < 0).sum())

    return (
        f"In {selected_year}, Latvia's strongest indicator is "
        f"{best['indicator_id']} — {best['indicator_name']} "
        f"with a normalized score of {best['Latvia_score']:.2f}. "
        f"The weakest indicator is {weakest['indicator_id']} — {weakest['indicator_name']} "
        f"with a score of {weakest['Latvia_score']:.2f}. "
        f"Latvia is above the Baltic average in {above_average_count} indicators "
        f"and below the Baltic average in {below_average_count} indicators. "
        f"The largest gap to the best Baltic result is in "
        f"{largest_gap['indicator_id']} — {largest_gap['indicator_name']}."
    )

def build_country_indicator_diagnostics(
    indicator_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
    selected_dimension: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data = indicator_data[indicator_data["year"] == selected_year].copy()

    if selected_dimension != "All":
        data = data[data["dimension"] == selected_dimension].copy()

    score_column = f"{selected_country}_score"
    rank_column = f"{selected_country}_rank"
    value_column = f"{selected_country}_value"
    gap_average_column = f"{selected_country}_gap_to_baltic_average_score"
    gap_best_column = f"{selected_country}_gap_to_best_baltic_score"

    required_columns = [
        score_column,
        rank_column,
        value_column,
        gap_average_column,
        gap_best_column,
    ]

    for column in required_columns:
        if column not in data.columns:
            data[column] = pd.NA

    data[score_column] = pd.to_numeric(data[score_column], errors="coerce")
    data[gap_average_column] = pd.to_numeric(data[gap_average_column], errors="coerce")
    data[gap_best_column] = pd.to_numeric(data[gap_best_column], errors="coerce")

    output_columns = [
        "indicator_id",
        "indicator_name",
        "dimension",
        "dimension_name",
        "direction",
        value_column,
        score_column,
        rank_column,
        gap_average_column,
        gap_best_column,
        "best_baltic_country",
        "best_baltic_score",
    ]

    available = data[data[score_column].notna()].copy()

    strengths = (
        available.sort_values(score_column, ascending=False)
        .head(7)[output_columns]
        .copy()
    )

    weaknesses = (
        available.sort_values(score_column, ascending=True)
        .head(7)[output_columns]
        .copy()
    )

    biggest_gaps = (
        available.sort_values(gap_best_column, ascending=True)
        .head(7)[output_columns]
        .copy()
    )

    return strengths, weaknesses, biggest_gaps


def build_country_indicator_summary_text(
    indicator_data: pd.DataFrame,
    selected_country: str,
    selected_year: int,
    selected_dimension: str,
) -> str:
    data = indicator_data[indicator_data["year"] == selected_year].copy()

    if selected_dimension != "All":
        data = data[data["dimension"] == selected_dimension].copy()

    score_column = f"{selected_country}_score"
    gap_average_column = f"{selected_country}_gap_to_baltic_average_score"
    gap_best_column = f"{selected_country}_gap_to_best_baltic_score"

    data[score_column] = pd.to_numeric(data[score_column], errors="coerce")
    data[gap_average_column] = pd.to_numeric(data[gap_average_column], errors="coerce")
    data[gap_best_column] = pd.to_numeric(data[gap_best_column], errors="coerce")

    valid = data[data[score_column].notna()].copy()

    if valid.empty:
        return f"No indicator scores are available for {selected_country} in {selected_year}."

    strongest = valid.sort_values(score_column, ascending=False).iloc[0]
    weakest = valid.sort_values(score_column, ascending=True).iloc[0]
    largest_gap = valid.sort_values(gap_best_column, ascending=True).iloc[0]

    above_average_count = int((valid[gap_average_column] > 0).sum())
    below_average_count = int((valid[gap_average_column] < 0).sum())

    dimension_text = (
        "all dimensions"
        if selected_dimension == "All"
        else f"dimension {selected_dimension}"
    )

    return (
        f"For {selected_country} in {selected_year}, across {dimension_text}, "
        f"the strongest indicator is {strongest['indicator_id']} — "
        f"{strongest['indicator_name']} with a score of {strongest[score_column]:.2f}. "
        f"The weakest indicator is {weakest['indicator_id']} — "
        f"{weakest['indicator_name']} with a score of {weakest[score_column]:.2f}. "
        f"{selected_country} is above the Baltic average in {above_average_count} indicators "
        f"and below the Baltic average in {below_average_count} indicators. "
        f"The largest gap to the best Baltic result is in "
        f"{largest_gap['indicator_id']} — {largest_gap['indicator_name']}."
    )

def get_indicator_methodology(
    methodology_data: pd.DataFrame,
    indicator_id: str,
) -> pd.Series | None:
    match = methodology_data[
        methodology_data["indicator_id"] == indicator_id
    ].copy()

    if match.empty:
        return None

    return match.iloc[0]

def get_indicator_unit(
    methodology_data: pd.DataFrame,
    indicator_id: str,
) -> str:
    match = methodology_data[
        methodology_data["indicator_id"] == indicator_id
    ].copy()

    if match.empty:
        return ""

    unit = match.iloc[0].get("unit", "")

    if pd.isna(unit):
        return ""

    return str(unit)


def get_indicator_source(
    methodology_data: pd.DataFrame,
    indicator_id: str,
) -> str:
    match = methodology_data[
        methodology_data["indicator_id"] == indicator_id
    ].copy()

    if match.empty:
        return ""

    source = match.iloc[0].get("source", "")

    if pd.isna(source):
        return ""

    return str(source)


def format_actual_value(value, unit: str = "") -> str:
    if pd.isna(value):
        return "n/a"

    value = float(value)

    if abs(value) >= 1_000_000:
        formatted = f"{value:,.0f}"
    elif abs(value) >= 10_000:
        formatted = f"{value:,.0f}"
    elif abs(value) >= 100:
        formatted = f"{value:,.2f}"
    elif abs(value) >= 1:
        formatted = f"{value:,.2f}"
    else:
        formatted = f"{value:,.4f}"

    formatted = formatted.replace(",", " ")

    if unit:
        return f"{formatted} {unit}"

    return formatted


def build_actual_value_table(
    selected_indicator: pd.Series,
    methodology_data: pd.DataFrame,
    indicator_id: str,
) -> pd.DataFrame:
    unit = get_indicator_unit(
        methodology_data=methodology_data,
        indicator_id=indicator_id,
    )

    rows = []

    for country in PRIMARY_COUNTRIES:
        raw_value = selected_indicator.get(f"{country}_value")
        score = selected_indicator.get(f"{country}_score")
        rank = selected_indicator.get(f"{country}_rank")

        rows.append(
            {
                "country": country,
                "actual_value": raw_value,
                "unit": unit,
                "actual_value_formatted": format_actual_value(raw_value, unit),
                "normalized_score_0_100": score,
                "rank": rank,
            }
        )

    sweden_value = selected_indicator.get("Sweden_value")

    if pd.notna(sweden_value):
        rows.append(
            {
                "country": "Sweden",
                "actual_value": sweden_value,
                "unit": unit,
                "actual_value_formatted": format_actual_value(sweden_value, unit),
                "normalized_score_0_100": pd.NA,
                "rank": pd.NA,
            }
        )

    baltic_average_value = selected_indicator.get("baltic_average_value")

    rows.append(
        {
            "country": "Baltic average",
            "actual_value": baltic_average_value,
            "unit": unit,
            "actual_value_formatted": format_actual_value(baltic_average_value, unit),
            "normalized_score_0_100": selected_indicator.get("baltic_average_score"),
            "rank": pd.NA,
        }
    )

    output = pd.DataFrame(rows)

    output["actual_value"] = pd.to_numeric(
        output["actual_value"],
        errors="coerce",
    )

    output["normalized_score_0_100"] = pd.to_numeric(
        output["normalized_score_0_100"],
        errors="coerce",
    )

    return output

def build_indicator_methodology_text(methodology_row: pd.Series | None) -> str:
    if methodology_row is None:
        return "No methodology metadata are available for this indicator."

    direction = methodology_row.get("direction", "")
    unit = methodology_row.get("unit", "")
    source = methodology_row.get("source", "")
    weight = methodology_row.get("indicator_weight_within_dimension", "")
    global_weight = methodology_row.get("global_weight", "")
    interpretation = methodology_row.get("interpretation", "")
    description = methodology_row.get("description", "")

    return (
        f"{description} "
        f"The indicator direction is '{direction}', meaning: {interpretation} "
        f"The unit is '{unit}'. "
        f"The data source is '{source}'. "
        f"The indicator weight within its dimension is {weight}, "
        f"and the global model weight is {global_weight}."
    )


def build_selected_indicator_interpretation(
    selected_indicator: pd.Series,
    selected_country: str,
    selected_year: int,
) -> str:
    score_column = f"{selected_country}_score"
    value_column = f"{selected_country}_value"
    rank_column = f"{selected_country}_rank"
    gap_average_column = f"{selected_country}_gap_to_baltic_average_score"
    gap_best_column = f"{selected_country}_gap_to_best_baltic_score"

    score = selected_indicator.get(score_column)
    value = selected_indicator.get(value_column)
    rank = selected_indicator.get(rank_column)
    gap_average = selected_indicator.get(gap_average_column)
    gap_best = selected_indicator.get(gap_best_column)
    best_country = selected_indicator.get("best_baltic_country")

    if pd.isna(score):
        return (
            f"No normalized score is available for {selected_country} "
            f"for this indicator in {selected_year}."
        )

    average_text = (
        f"{abs(gap_average):.2f} points above the Baltic average"
        if pd.notna(gap_average) and gap_average >= 0
        else f"{abs(gap_average):.2f} points below the Baltic average"
        if pd.notna(gap_average)
        else "with no Baltic average gap available"
    )

    best_gap_text = (
        f"{abs(gap_best):.2f} points from the best Baltic result"
        if pd.notna(gap_best)
        else "with no best-Baltic gap available"
    )

    return (
        f"In {selected_year}, {selected_country} has a raw value of {value} "
        f"and a normalized score of {score:.2f} for this indicator. "
        f"The country ranks {int(rank) if pd.notna(rank) else 'n/a'} among the Baltic countries. "
        f"It is {average_text} and {best_gap_text}. "
        f"The best Baltic country for this indicator is {best_country}."
    )

def build_v2_impact_summary_text(impact_df: pd.DataFrame, selected_year: int) -> str:
    data = impact_df[impact_df["year"] == selected_year].copy()

    if data.empty:
        return f"No v2 extension impact data are available for {selected_year}."

    data["score_delta_v2_32_minus_baseline_28"] = pd.to_numeric(
        data["score_delta_v2_32_minus_baseline_28"],
        errors="coerce",
    )

    best_gain = data.sort_values(
        "score_delta_v2_32_minus_baseline_28",
        ascending=False,
    ).iloc[0]

    largest_loss = data.sort_values(
        "score_delta_v2_32_minus_baseline_28",
        ascending=True,
    ).iloc[0]

    latvia = data[data["country"] == "Latvia"]

    if not latvia.empty:
        latvia_row = latvia.iloc[0]
        latvia_delta = latvia_row["score_delta_v2_32_minus_baseline_28"]
        latvia_rank_delta = latvia_row["rank_delta_v2_32_minus_baseline_28"]

        if latvia_rank_delta < 0:
            rank_text = f"Latvia improves its rank by {abs(int(latvia_rank_delta))} position."
        elif latvia_rank_delta > 0:
            rank_text = f"Latvia worsens its rank by {abs(int(latvia_rank_delta))} position."
        else:
            rank_text = "Latvia's rank does not change."

        latvia_text = (
            f"For Latvia, the v2 extension changes the score by {latvia_delta:.2f} points. "
            f"{rank_text}"
        )
    else:
        latvia_text = "Latvia impact data are not available."

    return (
        f"In {selected_year}, the largest positive effect from adding the four ENTSO-E v2 indicators "
        f"is observed for {best_gain['country']} "
        f"({best_gain['score_delta_v2_32_minus_baseline_28']:.2f} points). "
        f"The largest negative effect is observed for {largest_loss['country']} "
        f"({largest_loss['score_delta_v2_32_minus_baseline_28']:.2f} points). "
        f"{latvia_text}"
    )

def build_indicator_time_series(
    indicator_data: pd.DataFrame,
    indicator_id: str,
) -> pd.DataFrame:
    data = indicator_data[
        indicator_data["indicator_id"] == indicator_id
    ].copy()

    rows = []

    for _, row in data.iterrows():
        year = int(row["year"])

        for country in PRIMARY_COUNTRIES:
            rows.append(
                {
                    "year": year,
                    "country": country,
                    "series_type": "Baltic country",
                    "raw_value": row.get(f"{country}_value"),
                    "normalized_score": row.get(f"{country}_score"),
                    "rank": row.get(f"{country}_rank"),
                    "gap_to_baltic_average_score": row.get(
                        f"{country}_gap_to_baltic_average_score"
                    ),
                    "gap_to_best_baltic_score": row.get(
                        f"{country}_gap_to_best_baltic_score"
                    ),
                    "best_baltic_country": row.get("best_baltic_country"),
                    "baltic_average_value": row.get("baltic_average_value"),
                    "baltic_average_score": row.get("baltic_average_score"),
                }
            )

        rows.append(
            {
                "year": year,
                "country": "Baltic average",
                "series_type": "Baltic average",
                "raw_value": row.get("baltic_average_value"),
                "normalized_score": row.get("baltic_average_score"),
                "rank": pd.NA,
                "gap_to_baltic_average_score": pd.NA,
                "gap_to_best_baltic_score": pd.NA,
                "best_baltic_country": row.get("best_baltic_country"),
                "baltic_average_value": row.get("baltic_average_value"),
                "baltic_average_score": row.get("baltic_average_score"),
            }
        )

        sweden_value = row.get("Sweden_value")

        if pd.notna(sweden_value):
            rows.append(
                {
                    "year": year,
                    "country": "Sweden",
                    "series_type": "Reference country",
                    "raw_value": sweden_value,
                    "normalized_score": pd.NA,
                    "rank": pd.NA,
                    "gap_to_baltic_average_score": pd.NA,
                    "gap_to_best_baltic_score": pd.NA,
                    "best_baltic_country": row.get("best_baltic_country"),
                    "baltic_average_value": row.get("baltic_average_value"),
                    "baltic_average_score": row.get("baltic_average_score"),
                }
            )

    output = pd.DataFrame(rows)

    numeric_columns = [
        "raw_value",
        "normalized_score",
        "rank",
        "gap_to_baltic_average_score",
        "gap_to_best_baltic_score",
        "baltic_average_value",
        "baltic_average_score",
    ]

    for column in numeric_columns:
        output[column] = pd.to_numeric(output[column], errors="coerce")

    return output.sort_values(["year", "country"])


def build_indicator_time_series_summary(
    time_series_df: pd.DataFrame,
    selected_country: str,
    selected_indicator_id: str,
) -> str:
    country_data = time_series_df[
        time_series_df["country"] == selected_country
    ].copy()

    country_data = country_data[
        country_data["raw_value"].notna()
    ].sort_values("year")

    if country_data.empty:
        return (
            f"No historical raw values are available for {selected_country} "
            f"for indicator {selected_indicator_id}."
        )

    first = country_data.iloc[0]
    last = country_data.iloc[-1]

    raw_delta = last["raw_value"] - first["raw_value"]

    if first["raw_value"] != 0:
        raw_delta_pct = raw_delta / abs(first["raw_value"]) * 100
        raw_delta_pct_text = f" ({raw_delta_pct:.1f}%)"
    else:
        raw_delta_pct_text = ""

    direction_text = "increased" if raw_delta > 0 else "decreased" if raw_delta < 0 else "did not change"

    return (
        f"For {selected_country}, the raw value of {selected_indicator_id} "
        f"{direction_text} from {first['raw_value']:.2f} in {int(first['year'])} "
        f"to {last['raw_value']:.2f} in {int(last['year'])}. "
        f"The absolute change is {raw_delta:.2f}{raw_delta_pct_text}."
    )

def build_entsoe_summary_text(
    system_metrics_df: pd.DataFrame,
    selected_country: str,
    selected_year: int,
) -> str:
    data = system_metrics_df[
        (system_metrics_df["country"] == selected_country)
        & (system_metrics_df["year"] == selected_year)
    ].copy()

    if data.empty:
        return f"No ENTSO-E system metrics are available for {selected_country} in {selected_year}."

    row = data.iloc[0]

    average_price = row.get("average_price_eur_mwh")
    peak_load = row.get("peak_load_mw")
    total_energy = row.get("total_energy_gwh")
    price_volatility = row.get("price_volatility_std")
    negative_hours = row.get("negative_price_hours")
    high_hours = row.get("high_price_hours")

    return (
        f"In {selected_year}, {selected_country}'s average day-ahead electricity price was "
        f"{average_price:.2f} EUR/MWh. The peak load was {peak_load:.0f} MW, "
        f"and total observed electricity consumption was {total_energy:.2f} GWh. "
        f"Price volatility was {price_volatility:.2f}. "
        f"The system recorded {int(negative_hours)} negative-price hours and "
        f"{int(high_hours)} high-price hours."
    )

def build_key_findings(
    latest_df: pd.DataFrame,
    country_year_df: pd.DataFrame,
    impact_overall_df: pd.DataFrame,
    entsoe_system_metrics_df: pd.DataFrame,
    selected_year: int,
    selected_country: str,
) -> list[str]:
    findings = []

    year_summary = country_year_df[
        (country_year_df["year"] == selected_year)
        & (country_year_df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    if year_summary.empty:
        return [f"No TRILEMMA results are available for {selected_year}."]

    year_summary["overall_score"] = pd.to_numeric(
        year_summary["overall_score"],
        errors="coerce",
    )

    leader = year_summary.sort_values("overall_score", ascending=False).iloc[0]
    baltic_average = year_summary["overall_score"].mean()

    findings.append(
        f"{leader['country']} is the leading Baltic country in {selected_year} "
        f"with a TRILEMMA v2 score of {leader['overall_score']:.2f}."
    )

    selected_row = year_summary[year_summary["country"] == selected_country]

    if not selected_row.empty:
        row = selected_row.iloc[0]

        score = row["overall_score"]
        rank = int(row["overall_rank"])
        score_status = row.get("score_status", "n/a")
        coverage = row.get("indicator_coverage_pct", pd.NA)

        gap_to_average = score - baltic_average

        if gap_to_average >= 0:
            gap_text = f"{gap_to_average:.2f} points above"
        else:
            gap_text = f"{abs(gap_to_average):.2f} points below"

        findings.append(
            f"{selected_country} ranks {rank} in {selected_year} with "
            f"{score:.2f} points, which is {gap_text} the Baltic average "
            f"of {baltic_average:.2f}."
        )

        if score_status != "complete":
            findings.append(
                f"{selected_year} is marked as '{score_status}' for {selected_country}; "
                f"indicator coverage is {float(coverage):.1f}%, so this year should be interpreted cautiously."
            )

    impact_year = impact_overall_df[
        (impact_overall_df["year"] == selected_year)
        & (impact_overall_df["country"] == selected_country)
    ].copy()

    if not impact_year.empty:
        impact_row = impact_year.iloc[0]

        baseline_score = impact_row.get("baseline_28_overall_score")
        full_score = impact_row.get("full_v2_32_overall_score")
        score_delta = impact_row.get("score_delta_v2_32_minus_baseline_28")
        rank_delta = impact_row.get("rank_delta_v2_32_minus_baseline_28")

        if pd.notna(score_delta):
            if score_delta > 0:
                direction = "improves"
            elif score_delta < 0:
                direction = "reduces"
            else:
                direction = "does not change"

            if pd.notna(rank_delta):
                if rank_delta < 0:
                    rank_text = f"and improves the rank by {abs(int(rank_delta))} position"
                elif rank_delta > 0:
                    rank_text = f"and worsens the rank by {abs(int(rank_delta))} position"
                else:
                    rank_text = "and does not change the rank"
            else:
                rank_text = "with no rank-change information available"

            findings.append(
                f"The four ENTSO-E-based v2 indicators {direction} {selected_country}'s "
                f"score by {score_delta:.2f} points "
                f"({baseline_score:.2f} → {full_score:.2f}) {rank_text}."
            )

    entsoe_year = entsoe_system_metrics_df[
        (entsoe_system_metrics_df["country"] == selected_country)
        & (entsoe_system_metrics_df["year"] == selected_year)
    ].copy()

    if not entsoe_year.empty:
        entsoe_row = entsoe_year.iloc[0]

        avg_price = entsoe_row.get("average_price_eur_mwh")
        peak_load = entsoe_row.get("peak_load_mw")
        energy_gwh = entsoe_row.get("total_energy_gwh")
        high_price_hours = entsoe_row.get("high_price_hours")
        negative_price_hours = entsoe_row.get("negative_price_hours")

        findings.append(
            f"ENTSO-E data show that {selected_country}'s average day-ahead price in "
            f"{selected_year} was {avg_price:.2f} EUR/MWh, peak load was "
            f"{peak_load:.0f} MW, and total observed electricity consumption was "
            f"{energy_gwh:.2f} GWh."
        )

        findings.append(
            f"In {selected_year}, {selected_country} recorded "
            f"{int(negative_price_hours)} negative-price hours and "
            f"{int(high_price_hours)} high-price hours in the ENTSO-E monitor."
        )

    return findings

def build_dashboard_excel_export(
    latest_df: pd.DataFrame,
    country_year_df: pd.DataFrame,
    dimension_df: pd.DataFrame,
    indicator_df: pd.DataFrame,
    methodology_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    impact_overall_df: pd.DataFrame,
    impact_dimensions_df: pd.DataFrame,
    entsoe_system_metrics_df: pd.DataFrame,
    entsoe_price_yearly_df: pd.DataFrame,
    entsoe_load_yearly_df: pd.DataFrame,
    selected_year: int,
    selected_country: str,
) -> bytes:
    output = BytesIO()

    latest_export = latest_df.copy()

    country_trends_export = country_year_df[
        country_year_df["country"].isin(PRIMARY_COUNTRIES)
    ].copy()

    dimension_export = dimension_df[
        (dimension_df["year"] == selected_year)
        & (dimension_df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    indicator_export = indicator_df[
        indicator_df["year"] == selected_year
    ].copy()

    latvia_export = indicator_df[
        indicator_df["year"] == selected_year
    ][
        [
            "year",
            "dimension",
            "indicator_id",
            "indicator_name",
            "direction",
            "Latvia_value",
            "Latvia_score",
            "Latvia_rank",
            "Latvia_gap_to_baltic_average_score",
            "Latvia_gap_to_best_baltic_score",
            "best_baltic_country",
            "baltic_average_score",
        ]
    ].copy()

    impact_overall_export = impact_overall_df[
        impact_overall_df["year"] == selected_year
    ].copy()

    impact_dimensions_export = impact_dimensions_df[
        impact_dimensions_df["year"] == selected_year
    ].copy()

    entsoe_system_export = entsoe_system_metrics_df[
        entsoe_system_metrics_df["year"] == selected_year
    ].copy()

    entsoe_price_export = entsoe_price_yearly_df.copy()
    entsoe_load_export = entsoe_load_yearly_df.copy()

    overview_export = pd.DataFrame(
        [
            {
                "item": "selected_year",
                "value": selected_year,
            },
            {
                "item": "selected_country",
                "value": selected_country,
            },
            {
                "item": "latest_complete_year",
                "value": int(latest_df["year"].max()) if not latest_df.empty else None,
            },
            {
                "item": "primary_countries",
                "value": ", ".join(PRIMARY_COUNTRIES),
            },
            {
                "item": "model_version",
                "value": "TRILEMMA v2 32 indicators",
            },
        ]
    )

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        overview_export.to_excel(writer, sheet_name="Overview", index=False)
        latest_export.to_excel(writer, sheet_name="Latest year", index=False)
        country_trends_export.to_excel(writer, sheet_name="Country trends", index=False)
        dimension_export.to_excel(writer, sheet_name="Dimensions", index=False)
        indicator_export.to_excel(writer, sheet_name="Indicators", index=False)
        latvia_export.to_excel(writer, sheet_name="Latvia deep dive", index=False)
        impact_overall_export.to_excel(writer, sheet_name="V2 impact overall", index=False)
        impact_dimensions_export.to_excel(writer, sheet_name="V2 impact dimensions", index=False)
        entsoe_system_export.to_excel(writer, sheet_name="ENTSOE system", index=False)
        entsoe_price_export.to_excel(writer, sheet_name="ENTSOE prices yearly", index=False)
        entsoe_load_export.to_excel(writer, sheet_name="ENTSOE load yearly", index=False)
        methodology_df.to_excel(writer, sheet_name="Methodology", index=False)
        validation_df.to_excel(writer, sheet_name="Validation", index=False)

        workbook = writer.book

        for sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
            worksheet.freeze_panes = "A2"

            for column_cells in worksheet.columns:
                max_length = 0
                column_letter = column_cells[0].column_letter

                for cell in column_cells:
                    value = cell.value
                    if value is not None:
                        max_length = max(max_length, len(str(value)))

                adjusted_width = min(max(max_length + 2, 10), 45)
                worksheet.column_dimensions[column_letter].width = adjusted_width

            for cell in worksheet[1]:
                cell.style = "Headline 3"

    output.seek(0)
    return output.getvalue()

missing_files = check_files()

apply_visual_theme()
render_dashboard_header()

if missing_files:
    st.error("Trūkst dashboard-ready failu. Vispirms palaid aprēķinu pipeline.")
    st.code("python tools\\run_trilemma_v2_calculation_pipeline.py")
    st.write("Trūkstošie faili:")
    for item in missing_files:
        st.write(f"- {item}")
    st.stop()


country_year_df = load_csv(FILES["country_year"])
latest_df = load_csv(FILES["latest"])
indicator_df = load_csv(FILES["indicators"])
dimension_df = load_csv(FILES["dimensions"])
sweden_ref_df = load_csv(FILES["sweden_ref"])
methodology_df = load_csv(FILES["methodology"])
validation_df = load_csv(FILES["validation"])
manifest_text = load_text(FILES["manifest"])
impact_overall_df = load_csv(FILES["impact_overall"])
impact_dimensions_df = load_csv(FILES["impact_dimensions"])
impact_latest_df = load_csv(FILES["impact_latest"])

entsoe_price_daily_df = load_csv(FILES["entsoe_price_daily"])
entsoe_price_monthly_df = load_csv(FILES["entsoe_price_monthly"])
entsoe_price_yearly_df = load_csv(FILES["entsoe_price_yearly"])
entsoe_load_daily_df = load_csv(FILES["entsoe_load_daily"])
entsoe_load_monthly_df = load_csv(FILES["entsoe_load_monthly"])
entsoe_load_yearly_df = load_csv(FILES["entsoe_load_yearly"])
entsoe_system_metrics_df = load_csv(FILES["entsoe_system_metrics"])
entsoe_load_duration_df = load_csv(FILES["entsoe_load_duration"])

latest_complete_year = get_latest_complete_year(latest_df)
available_years = sorted(country_year_df["year"].dropna().astype(int).unique())
complete_years = sorted(
    country_year_df[
        (country_year_df["country"].isin(PRIMARY_COUNTRIES))
        & (country_year_df["score_status"] == "complete")
    ]["year"]
    .dropna()
    .astype(int)
    .unique()
)

st.sidebar.header("Navigation filters")

selected_year = st.sidebar.selectbox(
    "Year",
    available_years,
    index=available_years.index(latest_complete_year)
    if latest_complete_year in available_years
    else len(available_years) - 1,
)

selected_country = st.sidebar.selectbox(
    "Country",
    PRIMARY_COUNTRIES,
    index=PRIMARY_COUNTRIES.index("Latvia"),
)

dimension_options = ["All"] + sorted(
    methodology_df["dimension"].dropna().astype(str).unique().tolist()
)

selected_dimension = st.sidebar.selectbox(
    "Dimension",
    dimension_options,
)

st.sidebar.divider()
st.sidebar.write("Latest complete Baltic year:")
st.sidebar.success(str(latest_complete_year))

validation_failed = int((validation_df["status"] == "FAIL").sum())
if validation_failed == 0:
    st.sidebar.success("Validation: PASS")
else:
    st.sidebar.error(f"Validation: {validation_failed} failed checks")

render_dashboard_status_notice(
    selected_year=selected_year,
    latest_complete_year=latest_complete_year,
    validation_failed=validation_failed,
    complete_years=complete_years,
)


tab_overview, tab_key_findings, tab_trends, tab_dimensions, tab_indicators, tab_latvia, tab_impact, tab_entsoe, tab_methodology, tab_validation, tab_downloads = st.tabs(
    [
        "Overview",
        "Findings",
        "Trends",
        "Dimensions",
        "Indicators",
        "Latvia",
        "V2 impact",
        "ENTSO-E",
        "Methodology",
        "Validation",
        "Downloads",
    ]
)


with tab_overview:
    st.header("Executive overview")

    latest_sorted = latest_df.sort_values("overall_rank").copy()

    baltic_average = latest_sorted["baltic_average_overall_score"].iloc[0]
    leader = latest_sorted.iloc[0]
    latvia_row = latest_sorted[latest_sorted["country"] == "Latvia"].iloc[0]

    validation_failed = int((validation_df["status"] == "FAIL").sum())
    validation_status = "PASS" if validation_failed == 0 else f"{validation_failed} FAIL"

    selected_country_year = country_year_df[
        (country_year_df["country"] == selected_country)
        & (country_year_df["year"] == selected_year)
    ].copy()

    selected_overall_score = None
    selected_rank = None
    selected_coverage = None
    selected_status = None

    if not selected_country_year.empty:
        selected_overall_score = pd.to_numeric(
            selected_country_year.iloc[0].get("overall_score"),
            errors="coerce",
        )
        selected_rank = selected_country_year.iloc[0].get("overall_rank")
        selected_coverage = selected_country_year.iloc[0].get("indicator_coverage_pct")
        selected_status = selected_country_year.iloc[0].get("score_status")

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        render_kpi_card(
            "Latest complete year",
            str(latest_complete_year),
            "Main year for complete Baltic comparison.",
            "good",
        )

    with col2:
        render_kpi_card(
            "Baltic average",
            fmt_score(baltic_average),
            "Average overall score for Latvia, Estonia and Lithuania.",
            kpi_tone(baltic_average),
        )

    with col3:
        render_kpi_card(
            "Baltic leader",
            str(leader.get("country", "n/a")),
            f"{fmt_score(leader.get('overall_score', pd.NA))} points.",
            kpi_tone(leader.get("overall_score", pd.NA)),
        )

    with col4:
        render_kpi_card(
            f"{selected_country} overall score",
            fmt_score(selected_overall_score) if selected_overall_score is not None else "n/a",
            f"Rank {int(selected_rank)}" if pd.notna(selected_rank) else "Rank n/a",
            kpi_tone(selected_overall_score),
        )

    with col5:
        render_kpi_card(
            "Validation",
            validation_status,
            "Dashboard-ready checks passed." if validation_failed == 0 else "Review validation report.",
            "good" if validation_failed == 0 else "risk",
        )

    if selected_status == "complete":
        st.markdown(
            f"<div class='wec-status'>{selected_year} is a complete result year for {selected_country}. Indicator coverage: {fmt_pct(selected_coverage)}.</div>",
            unsafe_allow_html=True,
        )
    elif selected_status is not None:
        st.markdown(
            f"<div class='wec-status warn'>{selected_year} is marked as '{status_badge(selected_status)}' for {selected_country}. Indicator coverage: {fmt_pct(selected_coverage)}.</div>",
            unsafe_allow_html=True,
        )

    st.subheader(f"TRILEMMA triangle, {selected_year}")

    triangle_view = st.radio(
        "Triangle view",
        ["Selected country", "All Baltic countries"],
        horizontal=True,
        index=0,
    )

    triangle_countries = (
        [selected_country]
        if triangle_view == "Selected country"
        else PRIMARY_COUNTRIES
    )

    tri_col1, tri_col2 = st.columns([1.45, 1])

    with tri_col1:
        triangle_fig, triangle_comparison = build_trilemma_triangle_comparison_figure(
            dimension_data=dimension_df,
            country_year_data=country_year_df,
            countries=triangle_countries,
            selected_year=selected_year,
        )
        st.plotly_chart(triangle_fig, use_container_width=True)

    with tri_col2:
        if triangle_view == "Selected country":
            st.markdown("#### Core trilemma dimensions")

            selected_scores = triangle_comparison[
                triangle_comparison["country"] == selected_country
            ].copy()

            score_map = {
                row["dimension"]: row["dimension_score"]
                for _, row in selected_scores.iterrows()
            }

            label_map = {
                row["dimension"]: row["dimension_name"]
                for _, row in selected_scores.iterrows()
            }

            st.metric(label_map.get("A", "Energy security"), fmt_score(score_map.get("A")))
            st.metric(label_map.get("B", "Energy equity"), fmt_score(score_map.get("B")))
            st.metric(label_map.get("C", "Environmental sustainability"), fmt_score(score_map.get("C")))
            st.metric(label_map.get("D", "Country context"), fmt_score(score_map.get("D")))

            triangle_scores = selected_scores[selected_scores["dimension"].isin(["A", "B", "C"])][
                ["dimension", "dimension_name", "dimension_score"]
            ].rename(
                columns={
                    "dimension_name": "label",
                    "dimension_score": "score",
                }
            )

            st.info(
                build_trilemma_triangle_summary_text(
                    triangle_scores=triangle_scores,
                    selected_country=selected_country,
                    selected_year=selected_year,
                )
            )
        else:
            st.markdown("#### Baltic score matrix")

            score_matrix = build_trilemma_score_matrix(triangle_comparison)

            if not score_matrix.empty:
                st.dataframe(
                    score_matrix,
                    use_container_width=True,
                    hide_index=True,
                )

            st.info(
                "All three Baltic countries are shown on the same trilemma triangle. "
                "The chart compares the three core trilemma dimensions; the fourth model dimension is included in the table."
            )

    st.divider()

    st.subheader(f"Overall ranking, {latest_complete_year}")

    fig = px.bar(
        latest_sorted,
        x="country",
        y="overall_score",
        text="overall_score",
        title=f"TRILEMMA v2 overall score, {latest_complete_year}",
    )

    fig.update_traces(texttemplate="%{text:.2f}", textposition="outside")

    add_baltic_average_line(
        fig,
        average_value=float(baltic_average),
    )

    fig.update_layout(
        yaxis_title="Score, 0–100",
        xaxis_title="",
        yaxis=dict(range=[0, 100]),
    )

    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(
        latest_sorted[
            [
                "country",
                "overall_score",
                "overall_rank",
                "baltic_average_overall_score",
                "gap_to_baltic_average",
                "gap_to_baltic_best",
                "indicator_coverage_pct",
                "score_status",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

    st.info(
        "The first-page triangle is built from the calculated dimension scores of the three core trilemma dimensions. "
        "The fourth model dimension is shown separately because it extends the classical trilemma structure."
    )

with tab_key_findings:
    st.header("Key findings")

    st.write(
        "This section summarizes the main TRILEMMA v2, V2 extension impact and ENTSO-E system-monitor findings "
        "for the selected year and country."
    )

    findings = build_key_findings(
        latest_df=latest_df,
        country_year_df=country_year_df,
        impact_overall_df=impact_overall_df,
        entsoe_system_metrics_df=entsoe_system_metrics_df,
        selected_year=selected_year,
        selected_country=selected_country,
    )

    render_numbered_findings(findings)

    st.divider()

    st.subheader("Selected-year context")

    selected_year_summary = country_year_df[
        (country_year_df["year"] == selected_year)
        & (country_year_df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    if not selected_year_summary.empty:
        st.dataframe(
            selected_year_summary[
                [
                    "country",
                    "year",
                    "overall_score",
                    "overall_rank",
                    "indicator_coverage_pct",
                    "score_status",
                ]
            ].sort_values("overall_rank"),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("V2 extension impact context")

    selected_year_impact = impact_overall_df[
        impact_overall_df["year"] == selected_year
    ].copy()

    if not selected_year_impact.empty:
        st.dataframe(
            selected_year_impact[
                [
                    "country",
                    "baseline_28_overall_score",
                    "baseline_28_rank",
                    "full_v2_32_overall_score",
                    "full_v2_32_rank",
                    "score_delta_v2_32_minus_baseline_28",
                    "rank_delta_v2_32_minus_baseline_28",
                ]
            ].sort_values("full_v2_32_rank"),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("ENTSO-E system-monitor context")

    selected_year_entsoe = entsoe_system_metrics_df[
        entsoe_system_metrics_df["year"] == selected_year
    ].copy()

    if not selected_year_entsoe.empty:
        st.dataframe(
            selected_year_entsoe[
                [
                    "country",
                    "year",
                    "average_price_eur_mwh",
                    "price_volatility_std",
                    "negative_price_hours",
                    "high_price_hours",
                    "average_load_mw",
                    "peak_load_mw",
                    "total_energy_gwh",
                    "peak_to_average_ratio",
                ]
            ].sort_values("country"),
            use_container_width=True,
            hide_index=True,
        )

with tab_trends:
    st.header("Country trends")

    trend_df = country_year_df[country_year_df["country"].isin(PRIMARY_COUNTRIES)].copy()

    st.subheader("Overall score over time")

    fig = px.line(
        trend_df,
        x="year",
        y="overall_score",
        color="country",
        markers=True,
        title="TRILEMMA v2 overall score trend",
    )
    fig.update_layout(yaxis_title="Score, 0–100", xaxis_title="Year")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Result interpretation")

    st.write(
        build_latest_year_interpretation(latest_sorted)
    )

    st.subheader("Coverage status")

    coverage_fig = px.line(
        trend_df,
        x="year",
        y="indicator_coverage_pct",
        color="country",
        markers=True,
        title="Indicator coverage by year",
    )
    coverage_fig.update_layout(yaxis_title="Indicator coverage, %", xaxis_title="Year")
    st.plotly_chart(coverage_fig, use_container_width=True)

    st.dataframe(
        trend_df[
            [
                "country",
                "year",
                "overall_score",
                "overall_rank",
                "indicator_coverage_pct",
                "score_status",
                "gap_to_baltic_average",
            ]
        ].sort_values(["year", "overall_rank"]),
        use_container_width=True,
        hide_index=True,
    )


with tab_dimensions:
    st.header("Dimension analysis")

    dim_data = dimension_df[
        (dimension_df["year"] == selected_year)
        & (dimension_df["country"].isin(PRIMARY_COUNTRIES))
    ].copy()

    if selected_dimension != "All":
        dim_data = dim_data[dim_data["dimension"] == selected_dimension].copy()

    st.subheader(f"Dimension scores, {selected_year}")

    fig = px.bar(
        dim_data,
        x="dimension_name",
        y="dimension_score",
        color="country",
        barmode="group",
        text="dimension_score",
        title=f"Dimension scores, {selected_year}",
    )
    fig.update_traces(texttemplate="%{text:.2f}", textposition="outside")
    fig.update_layout(yaxis_title="Score, 0–100", xaxis_title="")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader(f"Dimension diagnostic summary — {selected_country}, {selected_year}")

    st.info(
        build_dimension_summary_text(
            dimension_data=dimension_df,
            selected_country=selected_country,
            selected_year=selected_year,
        )
    )

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### Baltic leaders by dimension")
        dimension_leaders = build_dimension_leader_table(
            dimension_data=dimension_df,
            selected_year=selected_year,
        )

        st.dataframe(
            dimension_leaders,
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.markdown(f"#### {selected_country} dimension gaps")
        selected_country_dimensions = build_selected_country_dimension_table(
            dimension_data=dimension_df,
            selected_country=selected_country,
            selected_year=selected_year,
        )

        st.dataframe(
            selected_country_dimensions,
            use_container_width=True,
            hide_index=True,
        )

    st.subheader(f"{selected_country} gap to Baltic average by dimension")

    gap_fig = px.bar(
        selected_country_dimensions.sort_values("gap_to_baltic_average_dimension"),
        x="gap_to_baltic_average_dimension",
        y="dimension_name",
        orientation="h",
        title=f"{selected_country} dimension score gap to Baltic average, {selected_year}",
    )

    gap_fig.update_layout(
        xaxis_title="Score points",
        yaxis_title="",
    )

    st.plotly_chart(gap_fig, use_container_width=True)

    st.subheader("Dimension ranking table")

    st.dataframe(
        dim_data[
            [
                "country",
                "year",
                "dimension",
                "dimension_name",
                "dimension_score",
                "dimension_rank",
                "dimension_coverage_pct",
                "score_status",
                "gap_to_baltic_average_dimension",
                "gap_to_best_baltic_dimension",
            ]
        ].sort_values(["dimension", "dimension_rank", "country"]),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader(f"{selected_country} dimension profile")

    country_dim = dimension_df[
        (dimension_df["country"] == selected_country)
        & (dimension_df["year"] == selected_year)
    ].copy()

    if not country_dim.empty:
        radar = go.Figure()
        radar.add_trace(
            go.Scatterpolar(
                r=country_dim["dimension_score"],
                theta=country_dim["dimension_name"],
                fill="toself",
                name=selected_country,
            )
        )
        radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            showlegend=True,
            title=f"{selected_country} dimension profile, {selected_year}",
        )
        st.plotly_chart(radar, use_container_width=True)


with tab_indicators:
    st.header("Indicator comparison")

    indicator_year_df = indicator_df[indicator_df["year"] == selected_year].copy()

    st.subheader(f"Indicator diagnostics — {selected_country}, {selected_year}")

    st.info(
        build_country_indicator_summary_text(
            indicator_data=indicator_df,
            selected_country=selected_country,
            selected_year=selected_year,
            selected_dimension=selected_dimension,
        )
    )

    strengths, weaknesses, biggest_gaps = build_country_indicator_diagnostics(
        indicator_data=indicator_df,
        selected_country=selected_country,
        selected_year=selected_year,
        selected_dimension=selected_dimension,
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("#### Strongest indicators")
        st.dataframe(
            strengths,
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.markdown("#### Weakest indicators")
        st.dataframe(
            weaknesses,
            use_container_width=True,
            hide_index=True,
        )

    with col3:
        st.markdown("#### Largest gaps to best Baltic")
        st.dataframe(
            biggest_gaps,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    if selected_dimension != "All":
        indicator_year_df = indicator_year_df[
            indicator_year_df["dimension"] == selected_dimension
        ].copy()

    indicator_options = (
        indicator_year_df[["indicator_id", "indicator_name"]]
        .drop_duplicates()
        .sort_values("indicator_id")
    )

    selected_indicator_id = st.selectbox(
        "Indicator",
        indicator_options["indicator_id"].tolist(),
        format_func=lambda x: f"{x} — {indicator_options[indicator_options['indicator_id'] == x]['indicator_name'].iloc[0]}",
    )

    selected_indicator = indicator_year_df[
        indicator_year_df["indicator_id"] == selected_indicator_id
    ].iloc[0]

    st.subheader(selected_indicator["indicator_name"])

    indicator_unit = get_indicator_unit(
        methodology_data=methodology_df,
        indicator_id=selected_indicator_id,
    )

    indicator_source = get_indicator_source(
        methodology_data=methodology_df,
        indicator_id=selected_indicator_id,
    )

    st.caption(
        f"Actual value unit: {indicator_unit if indicator_unit else 'not specified'} | "
        f"Source: {indicator_source if indicator_source else 'not specified'}"
    )

    actual_value_table = build_actual_value_table(
        selected_indicator=selected_indicator,
        methodology_data=methodology_df,
        indicator_id=selected_indicator_id,
    )

    st.subheader(f"Actual factual values, {selected_year}")

    metric_cols = st.columns(4)

    for idx, country in enumerate(PRIMARY_COUNTRIES):
        country_row = actual_value_table[
            actual_value_table["country"] == country
        ]

        if not country_row.empty:
            row = country_row.iloc[0]

            metric_cols[idx].metric(
                country,
                row["actual_value_formatted"],
                delta=f"Score {fmt_score(row['normalized_score_0_100'])}",
            )

    baltic_average_row = actual_value_table[
        actual_value_table["country"] == "Baltic average"
    ]

    if not baltic_average_row.empty:
        row = baltic_average_row.iloc[0]

        metric_cols[3].metric(
            "Baltic average",
            row["actual_value_formatted"],
            delta=f"Score {fmt_score(row['normalized_score_0_100'])}",
        )

    st.dataframe(
        actual_value_table[
            [
                "country",
                "actual_value_formatted",
                "actual_value",
                "unit",
                "normalized_score_0_100",
                "rank",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

    methodology_row = get_indicator_methodology(
        methodology_data=methodology_df,
        indicator_id=selected_indicator_id,
    )

    with st.expander("Indicator methodology and interpretation", expanded=True):
        st.write(
            build_indicator_methodology_text(
                methodology_row=methodology_row,
            )
        )

        st.write(
            build_selected_indicator_interpretation(
                selected_indicator=selected_indicator,
                selected_country=selected_country,
                selected_year=selected_year,
            )
        )

        if methodology_row is not None:
            methodology_cols = st.columns(5)

            methodology_cols[0].metric(
                "Dimension",
                methodology_row.get("dimension", "n/a"),
            )

            methodology_cols[1].metric(
                "Direction",
                methodology_row.get("direction", "n/a"),
            )

            methodology_cols[2].metric(
                "Unit",
                methodology_row.get("unit", "n/a"),
            )

            methodology_cols[3].metric(
                "Weight",
                methodology_row.get("indicator_weight_within_dimension", "n/a"),
            )

            methodology_cols[4].metric(
                "Global weight",
                methodology_row.get("global_weight", "n/a"),
            )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Dimension", selected_indicator["dimension"])
    col2.metric("Direction", selected_indicator["direction"])
    col3.metric("Best Baltic", selected_indicator["best_baltic_country"])
    col4.metric("Baltic average score", fmt_score(selected_indicator["baltic_average_score"]))

    country_rows = []

    for country in PRIMARY_COUNTRIES:
        country_rows.append(
            {
                "country": country,
                "raw_value": selected_indicator.get(f"{country}_value"),
                "score": selected_indicator.get(f"{country}_score"),
                "rank": selected_indicator.get(f"{country}_rank"),
                "gap_to_baltic_average_score": selected_indicator.get(
                    f"{country}_gap_to_baltic_average_score"
                ),
                "gap_to_best_baltic_score": selected_indicator.get(
                    f"{country}_gap_to_best_baltic_score"
                ),
            }
        )

    indicator_country_df = pd.DataFrame(country_rows)

    fig = px.bar(
        indicator_country_df,
        x="country",
        y="score",
        text="score",
        title=f"{selected_indicator_id}: normalized score, {selected_year}",
    )
    fig.update_traces(texttemplate="%{text:.2f}", textposition="outside")
    fig.update_layout(yaxis_title="Score, 0–100", xaxis_title="")
    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(
        indicator_country_df,
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Indicator time series")

    indicator_ts_df = build_indicator_time_series(
        indicator_data=indicator_df,
        indicator_id=selected_indicator_id,
    )

    indicator_ts_df["actual_value_formatted"] = indicator_ts_df["raw_value"].apply(
        lambda value: format_actual_value(value, indicator_unit)
    )

    st.info(
        build_indicator_time_series_summary(
            time_series_df=indicator_ts_df,
            selected_country=selected_country,
            selected_indicator_id=selected_indicator_id,
        )
    )

    st.markdown("#### Raw value trend")

    raw_trend_df = indicator_ts_df[
        indicator_ts_df["country"].isin(
            PRIMARY_COUNTRIES + ["Baltic average", "Sweden"]
        )
    ].copy()

    raw_fig = px.line(
        raw_trend_df,
        x="year",
        y="raw_value",
        color="country",
        markers=True,
        title=f"{selected_indicator_id}: raw value trend",
    )

    raw_fig.update_layout(
        xaxis_title="Year",
        yaxis_title=f"Actual value ({indicator_unit})" if indicator_unit else "Actual value",
    )

    st.plotly_chart(raw_fig, use_container_width=True)

    st.markdown("#### Normalized score trend")

    score_trend_df = indicator_ts_df[
        indicator_ts_df["country"].isin(PRIMARY_COUNTRIES + ["Baltic average"])
    ].copy()

    score_fig = px.line(
        score_trend_df,
        x="year",
        y="normalized_score",
        color="country",
        markers=True,
        title=f"{selected_indicator_id}: normalized score trend",
    )

    score_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="Score, 0–100",
        yaxis=dict(range=[0, 100]),
    )

    st.plotly_chart(score_fig, use_container_width=True)

    st.markdown("#### Rank trend")

    rank_trend_df = indicator_ts_df[
        indicator_ts_df["country"].isin(PRIMARY_COUNTRIES)
    ].copy()

    rank_fig = px.line(
        rank_trend_df,
        x="year",
        y="rank",
        color="country",
        markers=True,
        title=f"{selected_indicator_id}: Baltic rank trend",
    )

    rank_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="Rank",
        yaxis=dict(
            autorange="reversed",
            tickmode="array",
            tickvals=[1, 2, 3],
        ),
    )

    st.plotly_chart(rank_fig, use_container_width=True)

    st.markdown("#### Gap to Baltic average")

    gap_trend_df = indicator_ts_df[
        indicator_ts_df["country"].isin(PRIMARY_COUNTRIES)
    ].copy()

    gap_fig = px.line(
        gap_trend_df,
        x="year",
        y="gap_to_baltic_average_score",
        color="country",
        markers=True,
        title=f"{selected_indicator_id}: score gap to Baltic average",
    )

    gap_fig.add_hline(
        y=0,
        line_dash="dash",
        annotation_text="Baltic average",
        annotation_position="top left",
    )

    gap_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="Score gap",
    )

    st.plotly_chart(gap_fig, use_container_width=True)

    st.markdown("#### Historical comparison table")

    st.dataframe(
        indicator_ts_df[
            [
                "year",
                "country",
                "series_type",
                "actual_value_formatted",
                "raw_value",
                "normalized_score",
                "rank",
                "gap_to_baltic_average_score",
                "gap_to_best_baltic_score",
                "best_baltic_country",
            ]
        ].sort_values(["year", "series_type", "country"]),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Raw values and Sweden reference")

    sweden_value = selected_indicator.get("Sweden_value")
    sweden_status = selected_indicator.get("Sweden_status", "missing")

    reference_table = pd.DataFrame(
        [
            {
                "item": "Baltic average value",
                "value": selected_indicator.get("baltic_average_value"),
            },
            {
                "item": "Best Baltic value",
                "value": selected_indicator.get("best_baltic_value"),
            },
            {
                "item": "Sweden reference value",
                "value": sweden_value,
            },
            {
                "item": "Sweden reference status",
                "value": sweden_status,
            },
        ]
    )

    st.dataframe(reference_table, use_container_width=True, hide_index=True)

    st.caption(selected_indicator.get("latvia_position_summary", ""))


with tab_latvia:
    st.header("Latvia deep dive")

    latvia_indicators = indicator_df[indicator_df["year"] == selected_year].copy()

    if selected_dimension != "All":
        latvia_indicators = latvia_indicators[
            latvia_indicators["dimension"] == selected_dimension
        ].copy()

    latvia_table = latvia_indicators[
        [
            "year",
            "dimension",
            "indicator_id",
            "indicator_name",
            "direction",
            "Latvia_value",
            "Latvia_score",
            "Latvia_rank",
            "Latvia_gap_to_baltic_average_score",
            "Latvia_gap_to_best_baltic_score",
            "best_baltic_country",
            "baltic_average_score",
        ]
    ].copy()

    st.subheader(f"Latvia diagnostic summary, {selected_year}")

    st.info(
        build_latvia_summary_text(
            latvia_table=latvia_table,
            selected_year=selected_year,
        )
    )

    strengths, weaknesses, biggest_gaps = build_latvia_diagnostic_tables(latvia_table)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("#### Strongest indicators")
        st.dataframe(
            strengths[
                [
                    "indicator_id",
                    "indicator_name",
                    "dimension",
                    "Latvia_score",
                    "Latvia_rank",
                    "best_baltic_country",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.markdown("#### Weakest indicators")
        st.dataframe(
            weaknesses[
                [
                    "indicator_id",
                    "indicator_name",
                    "dimension",
                    "Latvia_score",
                    "Latvia_rank",
                    "best_baltic_country",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    with col3:
        st.markdown("#### Largest gaps to best Baltic")
        st.dataframe(
            biggest_gaps[
                [
                    "indicator_id",
                    "indicator_name",
                    "dimension",
                    "Latvia_score",
                    "Latvia_gap_to_best_baltic_score",
                    "best_baltic_country",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.subheader(f"Latvia indicators, {selected_year}")

    st.dataframe(
        latvia_table.sort_values(["dimension", "Latvia_rank", "indicator_id"]),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Latvia gap to Baltic average")

    fig = px.bar(
        latvia_table.sort_values("Latvia_gap_to_baltic_average_score"),
        x="Latvia_gap_to_baltic_average_score",
        y="indicator_id",
        orientation="h",
        title=f"Latvia indicator score gap to Baltic average, {selected_year}",
    )
    fig.update_layout(xaxis_title="Score points", yaxis_title="")
    st.plotly_chart(fig, use_container_width=True)

with tab_impact:
    st.header("V2 model extension impact")

    st.write(
        "This section compares the baseline 28-indicator model with the full TRILEMMA v2 32-indicator model. "
        "The difference shows the effect of adding the four new ENTSO-E-based indicators."
    )

    impact_year_df = impact_overall_df[
        impact_overall_df["year"] == selected_year
    ].copy()

    if impact_year_df.empty:
        st.warning(f"No v2 impact data available for {selected_year}.")
    else:
        st.subheader(f"Overall v2 extension impact, {selected_year}")

        st.info(
            build_v2_impact_summary_text(
                impact_df=impact_overall_df,
                selected_year=selected_year,
            )
        )

        col1, col2, col3 = st.columns(3)

        latvia_impact = impact_year_df[
            impact_year_df["country"] == "Latvia"
        ]

        if not latvia_impact.empty:
            latvia_impact_row = latvia_impact.iloc[0]

            col1.metric(
                "Latvia baseline 28",
                fmt_score(latvia_impact_row["baseline_28_overall_score"]),
                delta=f"Rank {int(latvia_impact_row['baseline_28_rank'])}",
            )

            col2.metric(
                "Latvia full v2 32",
                fmt_score(latvia_impact_row["full_v2_32_overall_score"]),
                delta=f"Rank {int(latvia_impact_row['full_v2_32_rank'])}",
            )

            col3.metric(
                "Latvia v2 impact",
                fmt_score(latvia_impact_row["score_delta_v2_32_minus_baseline_28"]),
                delta=f"Rank change {latvia_impact_row['rank_delta_v2_32_minus_baseline_28']:.0f}",
            )

        score_compare = impact_year_df[
            [
                "country",
                "baseline_28_overall_score",
                "full_v2_32_overall_score",
            ]
        ].melt(
            id_vars="country",
            var_name="model",
            value_name="overall_score",
        )

        score_compare["model"] = score_compare["model"].replace(
            {
                "baseline_28_overall_score": "Baseline 28",
                "full_v2_32_overall_score": "Full v2 32",
            }
        )

        fig = px.bar(
            score_compare,
            x="country",
            y="overall_score",
            color="model",
            barmode="group",
            text="overall_score",
            title=f"Baseline 28 vs full v2 32 overall score, {selected_year}",
        )

        fig.update_traces(texttemplate="%{text:.2f}", textposition="outside")
        fig.update_layout(
            yaxis_title="Score, 0–100",
            xaxis_title="",
            yaxis=dict(range=[0, 100]),
        )

        st.plotly_chart(fig, use_container_width=True)

        delta_fig = px.bar(
            impact_year_df.sort_values("score_delta_v2_32_minus_baseline_28"),
            x="score_delta_v2_32_minus_baseline_28",
            y="country",
            orientation="h",
            text="score_delta_v2_32_minus_baseline_28",
            title=f"Score impact of four new v2 indicators, {selected_year}",
        )

        delta_fig.update_traces(texttemplate="%{text:.2f}", textposition="outside")
        delta_fig.update_layout(
            xaxis_title="Score delta, full v2 32 minus baseline 28",
            yaxis_title="",
        )

        st.plotly_chart(delta_fig, use_container_width=True)

        st.subheader("Overall impact table")

        st.dataframe(
            impact_year_df[
                [
                    "country",
                    "year",
                    "baseline_28_overall_score",
                    "baseline_28_rank",
                    "full_v2_32_overall_score",
                    "full_v2_32_rank",
                    "score_delta_v2_32_minus_baseline_28",
                    "rank_delta_v2_32_minus_baseline_28",
                ]
            ].sort_values("full_v2_32_rank"),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader(f"Dimension-level v2 impact, {selected_year}")

    impact_dim_year_df = impact_dimensions_df[
        impact_dimensions_df["year"] == selected_year
    ].copy()

    if impact_dim_year_df.empty:
        st.warning(f"No dimension-level v2 impact data available for {selected_year}.")
    else:
        if selected_country:
            selected_country_impact = impact_dim_year_df[
                impact_dim_year_df["country"] == selected_country
            ].copy()
        else:
            selected_country_impact = impact_dim_year_df.copy()

        fig_dim = px.bar(
            selected_country_impact.sort_values("dimension"),
            x="dimension_name",
            y="dimension_score_delta_v2_32_minus_baseline_28",
            text="dimension_score_delta_v2_32_minus_baseline_28",
            title=f"{selected_country} dimension impact, full v2 32 minus baseline 28, {selected_year}",
        )

        fig_dim.update_traces(texttemplate="%{text:.2f}", textposition="outside")
        fig_dim.update_layout(
            yaxis_title="Dimension score delta",
            xaxis_title="",
        )

        st.plotly_chart(fig_dim, use_container_width=True)

        st.dataframe(
            selected_country_impact[
                [
                    "country",
                    "year",
                    "dimension",
                    "dimension_name",
                    "baseline_28_dimension_score",
                    "full_v2_32_dimension_score",
                    "dimension_score_delta_v2_32_minus_baseline_28",
                    "full_v2_32_dimension_rank",
                ]
            ].sort_values(["country", "dimension"]),
            use_container_width=True,
            hide_index=True,
        )

    st.caption(
        "A negative rank delta means that the country's rank improved, because rank 1 is the best position."
    )

with tab_entsoe:
    st.header("ENTSO-E system monitor")

    st.write(
        "This section uses standardized ENTSO-E data to show actual electricity market "
        "and power system dynamics for Latvia, Estonia and Lithuania."
    )

    entsoe_country_year = entsoe_system_metrics_df[
        (entsoe_system_metrics_df["country"] == selected_country)
        & (entsoe_system_metrics_df["year"] == selected_year)
    ].copy()

    if entsoe_country_year.empty:
        st.warning(
            f"No ENTSO-E system metrics available for {selected_country} in {selected_year}."
        )
    else:
        row = entsoe_country_year.iloc[0]

        st.subheader(f"System summary — {selected_country}, {selected_year}")

        st.info(
            build_entsoe_summary_text(
                system_metrics_df=entsoe_system_metrics_df,
                selected_country=selected_country,
                selected_year=selected_year,
            )
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Average price",
            f"{row['average_price_eur_mwh']:.2f} EUR/MWh",
        )

        col2.metric(
            "Peak load",
            f"{row['peak_load_mw']:.0f} MW",
        )

        col3.metric(
            "Total energy",
            f"{row['total_energy_gwh']:.2f} GWh",
        )

        col4.metric(
            "Price volatility",
            f"{row['price_volatility_std']:.2f}",
        )

        col5, col6, col7, col8 = st.columns(4)

        col5.metric(
            "Negative-price hours",
            f"{int(row['negative_price_hours'])}",
        )

        col6.metric(
            "High-price hours",
            f"{int(row['high_price_hours'])}",
        )

        col7.metric(
            "Extreme-price hours",
            f"{int(row['extreme_price_hours'])}",
        )

        col8.metric(
            "Peak / average load",
            f"{row['peak_to_average_ratio']:.2f}",
        )

    st.divider()

    st.subheader("Yearly electricity price comparison")

    price_yearly_fig = px.line(
        entsoe_price_yearly_df,
        x="year",
        y="average_price_eur_mwh",
        color="country",
        markers=True,
        title="Average day-ahead electricity price by year",
    )

    price_yearly_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="EUR/MWh",
    )

    st.plotly_chart(price_yearly_fig, use_container_width=True)

    st.subheader(f"Monthly electricity price, {selected_year}")

    price_monthly_year_df = entsoe_price_monthly_df[
        entsoe_price_monthly_df["year"] == selected_year
    ].copy()

    price_monthly_fig = px.line(
        price_monthly_year_df,
        x="month",
        y="average_price_eur_mwh",
        color="country",
        markers=True,
        title=f"Monthly average day-ahead electricity price, {selected_year}",
    )

    price_monthly_fig.update_layout(
        xaxis_title="Month",
        yaxis_title="EUR/MWh",
        xaxis=dict(tickmode="array", tickvals=list(range(1, 13))),
    )

    st.plotly_chart(price_monthly_fig, use_container_width=True)

    st.subheader("Price volatility and stress indicators")

    price_stress_df = entsoe_price_yearly_df[
        entsoe_price_yearly_df["year"] == selected_year
    ].copy()

    price_volatility_fig = px.bar(
        price_stress_df,
        x="country",
        y="price_volatility_std",
        text="price_volatility_std",
        title=f"Price volatility by country, {selected_year}",
    )

    price_volatility_fig.update_traces(
        texttemplate="%{text:.2f}",
        textposition="outside",
    )

    price_volatility_fig.update_layout(
        xaxis_title="",
        yaxis_title="Standard deviation of price",
    )

    st.plotly_chart(price_volatility_fig, use_container_width=True)

    stress_cols = [
        "country",
        "year",
        "average_price_eur_mwh",
        "min_price_eur_mwh",
        "max_price_eur_mwh",
        "p95_price_eur_mwh",
        "price_volatility_std",
        "negative_price_hours",
        "high_price_hours",
        "extreme_price_hours",
    ]

    st.dataframe(
        price_stress_df[stress_cols].sort_values("country"),
        use_container_width=True,
        hide_index=True,
    )

    st.divider()

    st.subheader("Yearly load and consumption comparison")

    load_yearly_fig = px.line(
        entsoe_load_yearly_df,
        x="year",
        y="average_load_mw",
        color="country",
        markers=True,
        title="Average load by year",
    )

    load_yearly_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="MW",
    )

    st.plotly_chart(load_yearly_fig, use_container_width=True)

    st.subheader(f"Monthly load profile, {selected_year}")

    load_monthly_year_df = entsoe_load_monthly_df[
        entsoe_load_monthly_df["year"] == selected_year
    ].copy()

    load_monthly_fig = px.line(
        load_monthly_year_df,
        x="month",
        y="average_load_mw",
        color="country",
        markers=True,
        title=f"Monthly average load, {selected_year}",
    )

    load_monthly_fig.update_layout(
        xaxis_title="Month",
        yaxis_title="MW",
        xaxis=dict(tickmode="array", tickvals=list(range(1, 13))),
    )

    st.plotly_chart(load_monthly_fig, use_container_width=True)

    st.subheader(f"Peak load comparison, {selected_year}")

    peak_load_df = entsoe_load_yearly_df[
        entsoe_load_yearly_df["year"] == selected_year
    ].copy()

    peak_fig = px.bar(
        peak_load_df,
        x="country",
        y="peak_load_mw",
        text="peak_load_mw",
        title=f"Peak load by country, {selected_year}",
    )

    peak_fig.update_traces(
        texttemplate="%{text:.0f}",
        textposition="outside",
    )

    peak_fig.update_layout(
        xaxis_title="",
        yaxis_title="MW",
    )

    st.plotly_chart(peak_fig, use_container_width=True)

    st.subheader("Total observed electricity consumption")

    energy_fig = px.line(
        entsoe_load_yearly_df,
        x="year",
        y="total_energy_gwh",
        color="country",
        markers=True,
        title="Total observed electricity consumption by year",
    )

    energy_fig.update_layout(
        xaxis_title="Year",
        yaxis_title="GWh",
    )

    st.plotly_chart(energy_fig, use_container_width=True)

    st.subheader(f"Load duration curve, {selected_year}")

    load_duration_year_df = entsoe_load_duration_df[
        entsoe_load_duration_df["year"] == selected_year
    ].copy()

    load_duration_fig = px.line(
        load_duration_year_df,
        x="exceedance_pct",
        y="load_mw",
        color="country",
        title=f"Load duration curve, {selected_year}",
    )

    load_duration_fig.update_layout(
        xaxis_title="Exceedance, %",
        yaxis_title="MW",
    )

    st.plotly_chart(load_duration_fig, use_container_width=True)

    st.subheader("ENTSO-E system metrics table")

    system_metrics_year_df = entsoe_system_metrics_df[
        entsoe_system_metrics_df["year"] == selected_year
    ].copy()

    st.dataframe(
        system_metrics_year_df[
            [
                "country",
                "year",
                "average_price_eur_mwh",
                "price_volatility_std",
                "negative_price_hours",
                "high_price_hours",
                "extreme_price_hours",
                "average_load_mw",
                "peak_load_mw",
                "p95_load_mw",
                "total_energy_gwh",
                "peak_to_average_ratio",
                "load_factor",
                "flexibility_gap_proxy",
            ]
        ].sort_values("country"),
        use_container_width=True,
        hide_index=True,
    )

    st.caption(
        "ENTSO-E monitor values are factual system and market indicators. "
        "They are not normalized TRILEMMA scores, but they help explain the underlying energy-system context."
    )

with tab_methodology:
    st.header("Methodology and indicator definitions")

    methodology_view = methodology_df.copy()

    if selected_dimension != "All":
        methodology_view = methodology_view[
            methodology_view["dimension"] == selected_dimension
        ].copy()

    st.subheader("Indicator reference")

    st.dataframe(
        methodology_view[
            [
                "indicator_id",
                "indicator_name",
                "description",
                "dimension",
                "dimension_name",
                "group",
                "direction",
                "normalization",
                "benchmark",
                "unit",
                "source",
                "indicator_weight_within_dimension",
                "dimension_weight",
                "global_weight",
                "interpretation",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Methodological limitations")

    st.markdown(
        """
        - The primary benchmark group is Latvia, Estonia and Lithuania.
        - Sweden is used as a reference country where data are available, but it is not part of the main Baltic normalization benchmark.
        - 2024 is the main interpretation year because it is the latest complete Baltic year.
        - 2020 and 2025 are partial-indicator years and should be interpreted cautiously.
        - The full v2 32-indicator model and the baseline 28-indicator model should not be mixed without explicitly stating which model is used.
        - Indicator scores are relative to the comparison group. A high score means stronger performance relative to the Baltic benchmark, not necessarily absolute policy sufficiency.
        - Rank changes should be interpreted carefully because the primary comparison group contains only three countries.
        - ENTSO-E system-monitor values are factual electricity-system and market indicators, not normalized TRILEMMA scores.
        - ENTSO-E data help explain power-system context, but they do not capture all aspects of energy policy, governance or long-term resilience.
        - Missing or partial data can affect trend interpretation, especially for 2020 and 2025.
        """
    )

    if manifest_text:
        with st.expander("Calculation pipeline manifest"):
            st.text(manifest_text)


with tab_validation:
    st.header("Validation and data quality")

    failed = validation_df[validation_df["status"] == "FAIL"].copy()

    if failed.empty:
        st.success("Dashboard-ready validation passed. Failed checks: 0.")
    else:
        st.error(f"Validation failed. Failed checks: {len(failed)}.")

    st.dataframe(validation_df, use_container_width=True, hide_index=True)

    st.subheader("Year status")

    st.dataframe(
        country_year_df[
            [
                "country",
                "year",
                "overall_score",
                "indicator_coverage_pct",
                "score_status",
            ]
        ].sort_values(["year", "country"]),
        use_container_width=True,
        hide_index=True,
    )


with tab_downloads:
    st.header("Downloads")

    st.subheader("Indicator audit downloads")

    audit_dir = Path("data/outputs/indicator_audit_downloads")
    audit_index_csv_path = audit_dir / "indicator_audit_index.csv"
    audit_index_xlsx_path = audit_dir / "indicator_audit_index.xlsx"
    audit_zip_path = audit_dir / "indicator_audit_downloads.zip"
    per_indicator_dir = audit_dir / "per_indicator"

    if not audit_dir.exists():
        st.warning(
            "Indicator audit downloads have not been generated yet. "
            "Run tools/generate_indicator_audit_downloads.py first."
        )
    else:
        col_audit_1, col_audit_2, col_audit_3 = st.columns(3)

        with col_audit_1:
            if audit_zip_path.exists():
                st.download_button(
                    label="Download full indicator audit ZIP",
                    data=audit_zip_path.read_bytes(),
                    file_name="indicator_audit_downloads.zip",
                    mime="application/zip",
                    key="download_indicator_audit_zip",
                )
            else:
                st.info("Full indicator audit ZIP not found.")

        with col_audit_2:
            if audit_index_xlsx_path.exists():
                st.download_button(
                    label="Download audit index Excel",
                    data=audit_index_xlsx_path.read_bytes(),
                    file_name="indicator_audit_index.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="download_indicator_audit_index_xlsx",
                )
            else:
                st.info("Audit index Excel not found.")

        with col_audit_3:
            if audit_index_csv_path.exists():
                st.download_button(
                    label="Download audit index CSV",
                    data=audit_index_csv_path.read_bytes(),
                    file_name="indicator_audit_index.csv",
                    mime="text/csv",
                    key="download_indicator_audit_index_csv",
                )
            else:
                st.info("Audit index CSV not found.")

        if audit_index_csv_path.exists():
            audit_index_df = pd.read_csv(audit_index_csv_path)

            st.caption(
                "Indicator-level audit package: calculation values, TRILEMMA scores, "
                "methodology, validation context and raw data inventory."
            )

            preferred_audit_columns = [
                "indicator_id",
                "coverage_pct_by_rows",
                "raw_files_count",
                "raw_estimated_records_or_points",
                "raw_status",
            ]
            available_audit_columns = [
                col for col in preferred_audit_columns if col in audit_index_df.columns
            ]

            if available_audit_columns:
                st.dataframe(
                    audit_index_df[available_audit_columns],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.dataframe(audit_index_df, use_container_width=True, hide_index=True)

            if "indicator_id" in audit_index_df.columns and per_indicator_dir.exists():
                indicator_options = sorted(
                    audit_index_df["indicator_id"].dropna().astype(str).unique()
                )

                selected_audit_indicator = st.selectbox(
                    "Select indicator audit file",
                    indicator_options,
                    key="selected_indicator_audit_download",
                )

                indicator_audit_file = per_indicator_dir / f"{selected_audit_indicator}__audit.xlsx"

                if not indicator_audit_file.exists():
                    matching_files = [
                        path
                        for path in sorted(per_indicator_dir.glob("*.xlsx"))
                        if path.stem.startswith(selected_audit_indicator)
                    ]
                    indicator_audit_file = matching_files[0] if matching_files else None

                if indicator_audit_file and indicator_audit_file.exists():
                    st.download_button(
                        label=f"Download selected indicator audit: {selected_audit_indicator}",
                        data=indicator_audit_file.read_bytes(),
                        file_name=indicator_audit_file.name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"download_indicator_audit_{selected_audit_indicator}",
                    )
                else:
                    st.warning("Selected indicator audit Excel file was not found.")

    st.subheader("Full Excel export")

    excel_export = build_dashboard_excel_export(
        latest_df=latest_df,
        country_year_df=country_year_df,
        dimension_df=dimension_df,
        indicator_df=indicator_df,
        methodology_df=methodology_df,
        validation_df=validation_df,
        impact_overall_df=impact_overall_df,
        impact_dimensions_df=impact_dimensions_df,
        entsoe_system_metrics_df=entsoe_system_metrics_df,
        entsoe_price_yearly_df=entsoe_price_yearly_df,
        entsoe_load_yearly_df=entsoe_load_yearly_df,
        selected_year=selected_year,
        selected_country=selected_country,
    )

    st.download_button(
        label="Download full TRILEMMA v2 Excel report",
        data=excel_export,
        file_name=f"TRILEMMA_v2_dashboard_export_{selected_year}_{selected_country}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    st.divider()

    st.write("Download dashboard-ready input tables.")

    col1, col2 = st.columns(2)

    with col1:
        make_csv_download(
            country_year_df,
            "country_year_summary_v2_32.csv",
            "Download country-year summary",
        )

        make_csv_download(
            indicator_df,
            "indicator_dashboard_v2_32.csv",
            "Download indicator dashboard table",
        )

        make_csv_download(
            dimension_df,
            "dimension_dashboard_v2_32.csv",
            "Download dimension dashboard table",
        )

        make_csv_download(
            methodology_df,
            "methodology_indicator_reference_v2_32.csv",
            "Download methodology reference",
        )
        make_csv_download(
            latest_df,
            "latest_complete_year_summary_v2_32.csv",
            "Download latest complete year summary",
        )

        make_csv_download(
            sweden_ref_df,
            "baltic_vs_sweden_reference_v2_32.csv",
            "Download Baltic vs Sweden reference",
        )

        make_csv_download(
            validation_df,
            "validation_report_v2_32.csv",
            "Download validation report",
        )

        make_csv_download(
            impact_overall_df,
            "v2_extension_impact_overall.csv",
            "Download v2 overall impact",
        )

        make_csv_download(
            impact_dimensions_df,
            "v2_extension_impact_dimensions.csv",
            "Download v2 dimension impact",
        )

        make_csv_download(
            impact_latest_df,
            "v2_extension_impact_latest_complete_year.csv",
            "Download v2 latest-year impact",
        )

    with col2:

        make_csv_download(
            entsoe_price_daily_df,
            "entsoe_price_daily.csv",
            "Download ENTSO-E daily prices",
        )

        make_csv_download(
            entsoe_price_monthly_df,
            "entsoe_price_monthly.csv",
            "Download ENTSO-E monthly prices",
        )

        make_csv_download(
            entsoe_price_yearly_df,
            "entsoe_price_yearly.csv",
            "Download ENTSO-E yearly prices",
        )

        make_csv_download(
            entsoe_load_daily_df,
            "entsoe_load_daily.csv",
            "Download ENTSO-E daily load",
        )

        make_csv_download(
            entsoe_load_monthly_df,
            "entsoe_load_monthly.csv",
            "Download ENTSO-E monthly load",
        )

        make_csv_download(
            entsoe_load_yearly_df,
            "entsoe_load_yearly.csv",
            "Download ENTSO-E yearly load",
        )

        make_csv_download(
            entsoe_system_metrics_df,
            "entsoe_system_metrics_yearly.csv",
            "Download ENTSO-E system metrics",
        )

        make_csv_download(
            entsoe_load_duration_df,
            "entsoe_load_duration_curve.csv",
            "Download ENTSO-E load duration curve",
        )

        if manifest_text:
            st.download_button(
                label="Download calculation manifest",
                data=manifest_text.encode("utf-8"),
                file_name="calculation_pipeline_manifest_v2_32.txt",
                mime="text/plain",
                use_container_width=True,
            )