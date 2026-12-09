import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit.components.v1 import html

ROOT = Path(__file__).parent
YEARS = tuple(range(2021, 2026))
COUNTRIES = {"FI": "Finland", "SE": "Sweden", "NO": "Norway", "DK": "Denmark"}
REQUIRED = ["org_number", "company_name", "funding_year", "awarded_eur"]
COMPANY_KEY = ["country_code", "org_number"]
CHART_COLORS = ["#397653", "#277985", "#975D36", "#745A9C", "#637933", "#A44B65"]

st.set_page_config(page_title="Nordic BioFunding", layout="wide")
st.markdown("""
<style>
[data-testid="stTopNavLink"] {
    padding: 0.6rem 0.9rem;
    min-height: 2.75rem;
}
[data-testid="stTopNavLink"] span, [data-testid="stTopNavLink"] p {
    font-size: 1.08rem;
    font-weight: 650;
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def read_country(path, modified_at, country_code):
    frame = pd.read_csv(path, dtype={"org_number": "string", "company_name": "string"})
    missing = set(REQUIRED) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
    if "country_code" in frame and not frame["country_code"].eq(country_code).all():
        raise ValueError("Country codes must match the filename.")
    frame["country_code"] = country_code
    for column in ("org_number", "company_name"):
        frame[column] = frame[column].str.strip().replace("", pd.NA)
    frame["funding_year"] = pd.to_numeric(frame["funding_year"], errors="raise")
    frame["awarded_eur"] = pd.to_numeric(frame["awarded_eur"], errors="raise")
    if "funder" not in frame:
        frame["funder"] = pd.NA
    frame["funder"] = frame["funder"].astype("string").str.strip().replace("", pd.NA)
    if "bio_category" not in frame:
        frame["bio_category"] = pd.NA
    frame = frame.dropna(subset=["org_number", "company_name", "awarded_eur"])
    return frame.loc[frame["funding_year"].isin(YEARS)].copy()


def load_data():
    frames = []
    errors = []
    for code, country in COUNTRIES.items():
        path = ROOT / "data" / f"{code}.csv"
        if path.is_file():
            try:
                frames.append(read_country(path, path.stat().st_mtime_ns, code))
            except (OSError, ValueError) as error:
                errors.append(f"{country}: {error}")
    for error in errors:
        st.warning(error)
    columns = ["country_code", *REQUIRED, "bio_category", "funder"]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=columns)


@st.cache_data(show_spinner=False)
def sector_labels():
    with (ROOT / "assets/sector_labels.json").open(encoding="utf-8") as file:
        return json.load(file)


MAP_HOVER_CSS = """
body { margin: 0; }

.country-card {
    position: fixed;
    z-index: 1;
    pointer-events: none;
    box-sizing: border-box;
    width: min(292px, calc(100vw - 12px));
    padding: 12px 14px;
    background: white;
    color: #263f32;
    border: 1px solid #d6e6da;
    border-radius: 12px;
    box-shadow: 0 5px 20px #263f3220;
    font: 13px/1.35 system-ui, sans-serif;
}

.country-card > strong {
    display: block;
    font-size: 15px;
}

.country-summary {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 2px 10px;
    margin-top: 2px;
}

.country-summary strong { font-size: 14px; }
.country-summary span { color: #52665a; }

.country-sectors {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 9px;
    padding-top: 9px;
    border-top: 1px solid #e6eee8;
}

.funding-ring {
    position: relative;
    flex: 0 0 46px;
    height: 46px;
    border-radius: 50%;
}

.funding-ring::after {
    content: "";
    position: absolute;
    inset: 9px;
    border-radius: 50%;
    background: white;
}

.country-sectors ul {
    flex: 1;
    min-width: 0;
    list-style: none;
    padding: 0;
    margin: 0;
}

.country-sectors li {
    display: grid;
    grid-template-columns: 7px minmax(0, 1fr) auto;
    align-items: center;
    gap: 5px;
    font-size: 12px;
}

.country-sectors li + li { margin-top: 4px; }

.country-sectors li::before {
    content: "";
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--swatch, transparent);
}

.sector-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.sector-value { font-variant-numeric: tabular-nums; }
"""

MAP_HOVER_JS = """
const map = document.getElementById('{plot_id}');
const card = document.createElement('div');
card.className = 'country-card';
card.hidden = true;
document.body.appendChild(card);

const detailLine = (text, tag = 'span') => {
    const line = document.createElement(tag);
    line.textContent = text;
    return line;
};

const colors = ['#286449', '#69a37a', '#396d7a', '#a8c788', '#c4d2cb'];
const euro = new Intl.NumberFormat('en-IE', {
    style: 'currency', currency: 'EUR', maximumFractionDigits: 0,
});
const percent = new Intl.NumberFormat('en', {
    style: 'percent', maximumFractionDigits: 1,
});

const shortSectors = new Map([
    ['Biotechnology, bio-based materials and development of supplements and herbal products', 'Biotech and bio-based products'],
    ['Glucose monitoring; wearable and needle-free health technology', 'Glucose monitoring'],
    ['Precision fermentation; synthetic biology; food proteins', 'Precision fermentation'],
]);

function addSectorBreakdown(sectors, pieAvailable) {
    const section = document.createElement('div');
    section.className = 'country-sectors';
    section.setAttribute('aria-label', 'Funding by sector');
    const total = sectors.reduce((sum, [, value]) => sum + value, 0);
    if (pieAvailable) {
        let start = 0;
        const stops = sectors.map(([, value], index) => {
            const end = start + (value / total) * 100;
            const stop = colors[index] + ' ' + start + '% ' + end + '%';
            start = end;
            return stop;
        });
        const ring = detailLine('');
        ring.className = 'funding-ring';
        ring.style.background = 'conic-gradient(' + stops.join(', ') + ')';
        ring.setAttribute('aria-hidden', 'true');
        section.append(ring);
    }
    const legend = document.createElement('ul');
    sectors.forEach(([name, value], index) => {
        const label = detailLine(shortSectors.get(name) ?? name.split(';')[0]);
        label.className = 'sector-name';
        label.title = name;
        const amount = detailLine(pieAvailable ? percent.format(value / total) : euro.format(value));
        amount.className = 'sector-value';
        const item = document.createElement('li');
        if (pieAvailable) item.style.setProperty('--swatch', colors[index]);
        item.append(label, amount);
        legend.append(item);
    });
    section.append(legend);
    card.append(section);
}

function showCountry(event) {
    const point = event.points[0];
    const country = detailLine(point.location, 'strong');
    card.replaceChildren(country);
    if (!point.customdata) {
        card.append(detailLine('No records for this year'));
    } else {
        const [count, sectors, pieAvailable] = point.customdata;
        const summary = document.createElement('div');
        summary.className = 'country-summary';
        const amount = detailLine(euro.format(point.z), 'strong');
        const companyCount = detailLine(count + (count === 1 ? ' company' : ' companies'));
        summary.append(amount, companyCount);
        card.append(summary);
        addSectorBreakdown(sectors, pieAvailable);
    }
    card.hidden = false;
    const pointer = event.event;
    const x = pointer?.clientX ?? 12;
    const y = pointer?.clientY ?? 12;
    const left = x + 14 + card.offsetWidth <= innerWidth ? x + 14 : x - 14 - card.offsetWidth;
    card.style.left = Math.max(4, Math.min(left, innerWidth - card.offsetWidth - 4)) + 'px';
    card.style.top = Math.max(0, Math.min(y + 12, innerHeight - card.offsetHeight - 4)) + 'px';
}

map.on('plotly_hover', showCountry);
map.on('plotly_click', showCountry);
map.on('plotly_unhover', () => { card.hidden = true; });
map.addEventListener('pointerleave', () => { card.hidden = true; });
"""


def sector_breakdown(data):
    sectors = data["bio_category"].replace(sector_labels()).fillna("Unspecified")
    totals = data.groupby(["country_code", sectors])["awarded_eur"].sum()
    breakdown = {}
    for code, amounts in totals.groupby(level=0):
        amounts = amounts.droplevel(0).sort_values(ascending=False)
        slices = [[name, float(value)] for name, value in amounts.head(4).items()]
        if len(amounts) > 4:
            slices.append(["Other", float(amounts.iloc[4:].sum())])
        pie_available = amounts.ge(0).all() and amounts.sum() > 0
        breakdown[code] = [slices, bool(pie_available)]
    return breakdown


def funding_map(data, color_range):
    with (ROOT / "assets/nordic_countries.geojson").open(encoding="utf-8") as file:
        borders = json.load(file)

    fig = go.Figure()
    totals = data.groupby("country_code")["awarded_eur"].sum()
    breakdown = sector_breakdown(data)
    counts = data.groupby("country_code")["org_number"].nunique()
    no_data = [name for code, name in COUNTRIES.items() if code not in totals]
    if no_data:
        fig.add_choropleth(
            geojson=borders, featureidkey="properties.ADMIN", locations=no_data,
            z=[0] * len(no_data), colorscale=[[0, "#D5DED8"], [1, "#D5DED8"]],
            showscale=False, marker_line_color="white",
            hoverinfo="none",
        )
    if not totals.empty:
        fig.add_choropleth(
            geojson=borders, featureidkey="properties.ADMIN",
            locations=[COUNTRIES[code] for code in totals.index],
            z=totals.tolist(),
            customdata=[
                [int(counts[code]), *breakdown[code]]
                for code in totals.index
            ],
            zmin=color_range[0], zmax=color_range[1],
            colorscale=["#C4DFC9", "#75A985", "#397653", "#263F32"],
            marker_line_color="white",
            colorbar=dict(title="Funding", tickprefix="€", tickformat=".3s", thickness=12),
            hoverinfo="none",
        )

    fig.update_geos(
        projection_type="mercator", visible=False, showland=True, showcountries=True,
        landcolor="#E9EEE9", countrycolor="white", bgcolor="#EAF2F5",
        center=dict(lat=64, lon=19.5), lonaxis_range=[-2, 43], lataxis_range=[53, 73],
        projection_scale=1.15,
    )
    fig.update_layout(
        height=850, margin=dict(l=0, r=0, t=0, b=0), dragmode=False,
        paper_bgcolor="white", hoverlabel=dict(bgcolor="white", font_color="#263F32"),
    )
    return fig


def overview():
    st.title("Nordic BioFunding")
    st.caption("Public funding for biotechnology and health technology · 2021–2025")
    data = load_data()
    with st.container(key="year-control"):
        year = st.select_slider("Funding year", options=YEARS, value=YEARS[-1], key="map_year")
    annual = data[data["funding_year"].eq(year)]
    annual_totals = data.groupby(["funding_year", "country_code"])["awarded_eur"].sum()
    color_range = (min(0, annual_totals.min()), max(1, annual_totals.max()))
    covered = set(annual["country_code"])
    missing = [name for code, name in COUNTRIES.items() if code not in covered]
    amount = f"€{annual['awarded_eur'].sum():,.0f}" if covered else "—"
    nordic_subsidies_million_eur = {
        2021: 32_230,
        2022: 28_490,
        2023: 24_950,
        2024: 24_070,
        2025: 24_410,
    }
    reference_amount = nordic_subsidies_million_eur[year] * 1_000_000
    

    st.markdown("""
        <style>
        .st-key-year-control {
            background: #F2F7F3;
            border: 1px solid #D6E6DA;
            border-radius: 0.9rem;
            padding: 0.8rem 1.2rem 0.4rem;
        }
        .st-key-year-control [role="slider"] { cursor: grab; }
        .st-key-year-control [role="slider"]:active { cursor: grabbing; }
        .funding-total {
            background: #F2F7F3;
            border: 1px solid #D6E6DA;
            border-radius: 0.9rem;
            padding: 1.15rem 1rem;
            text-align: center;
        }
        .funding-total .reference-total {
            display: block;
            margin-top: 0.6rem;
            color: #42604E;
        }
        .funding-total strong {
            display: block;
            color: #263F32;
            font-size: clamp(2rem, 6vw, 4.5rem);
            line-height: 1.15;
            font-variant-numeric: tabular-nums;
        }
        @media (prefers-reduced-motion: no-preference) {
            [class*="st-key-funding-year-"] { animation: funding-fade 180ms ease-out; }
        }
        @keyframes funding-fade { from { opacity: 0.55; } to { opacity: 1; } }
        </style>
    """, unsafe_allow_html=True)

    with st.container(key=f"funding-year-{year}"):
        st.markdown(
            f'<div class="funding-total"><span>Total awarded funding · {year}</span>'
            f'<strong>{amount}</strong>'
            f'<span class="reference-total">For context, general government '
            f'subsidies across Finland, Sweden, Norway and Denmark totalled '
            f'about €{reference_amount / 1_000_000_000:,.2f} billion in {year} '
            f'(Eurostat).</span></div>',
            unsafe_allow_html=True,
        )
        if missing:
            st.caption(f"No records for {year}: {', '.join(missing)}.")
        try:
            fig = funding_map(annual, color_range)
            map_html = fig.to_html(
                full_html=False, include_plotlyjs="cdn", div_id="funding-map",
                post_script=MAP_HOVER_JS,
                config={"scrollZoom": False, "displayModeBar": False, "doubleClick": False, "responsive": True},
            )
            html(f"<style>{MAP_HOVER_CSS}</style>{map_html}", height=850)
            st.caption("Hover or tap a country to see how its recorded funding is split by sector.")
        except OSError:
            st.error("The country boundaries file could not be opened.")


def companies():
    st.title("Companies")
    all_data = load_data()
    data = all_data
    search_col, country_col, year_col = st.columns([2, 1, 1])
    search = search_col.text_input("Search by company name or registration number").strip()
    country = country_col.selectbox(
        "Country", ["All countries", *COUNTRIES],
        format_func=lambda value: COUNTRIES.get(value, value),
    )
    year = year_col.selectbox("Funding year", ["All years", *YEARS])

    if country in COUNTRIES:
        data = data[data["country_code"].eq(country)]
    if year in YEARS:
        data = data[data["funding_year"].eq(year)]
    if search:
        matches = data["org_number"].str.contains(search, case=False, regex=False, na=False)
        matches |= data["company_name"].str.contains(search, case=False, regex=False, na=False)
        # Keep every selected funding row for a company matched by any of its names.
        matched_ids = pd.MultiIndex.from_frame(data.loc[matches, COMPANY_KEY])
        data = data[pd.MultiIndex.from_frame(data[COMPANY_KEY]).isin(matched_ids)]
    if data.empty:
        st.info("No companies match the selected filters.")
        return

    view = (
        data.sort_values("funding_year")
        .groupby(COMPANY_KEY, as_index=False)
        .agg(
            company_name=("company_name", "last"),
            bio_category=("bio_category", "last"),
            funding_year=("funding_year", lambda years: ", ".join(map(str, sorted(set(years.astype(int)))))),
            funder=("funder", lambda names: ", ".join(sorted(set(names.dropna())))),
            awarded_eur=("awarded_eur", "sum"),
        )
        .sort_values(["awarded_eur", "company_name"], ascending=[False, True])
    )
    view["funder"] = view["funder"].replace("", "Unspecified")
    view["country_code"] = view["country_code"].map(COUNTRIES)
    view["bio_category"] = view["bio_category"].replace(sector_labels()).fillna("Unspecified")
    st.caption(f"{len(view):,} {'company' if len(view) == 1 else 'companies'} · one row per registered company")
    st.dataframe(
        view[["company_name", "country_code", "org_number", "bio_category",
              "funding_year", "funder", "awarded_eur"]],
        width="stretch", hide_index=True,
        column_config={
            "company_name": "Company", "country_code": "Country",
            "org_number": "Registration number", "bio_category": "Sector",
            "funding_year": "Funding years",
            "funder": "Funding organisation",
            "awarded_eur": st.column_config.NumberColumn("Awarded funding (€)", format="localized"),
        },
    )


    st.subheader("Compare company funding")
    options = {}
    country_codes = {name: code for code, name in COUNTRIES.items()}
    for company in view.itertuples(index=False):
        code = country_codes[company.country_code]
        options[(code, company.org_number)] = (
            f"{company.company_name} · {company.country_code} · {company.org_number}"
        )
    selected = st.multiselect(
        "Select companies from the table", options,
        format_func=options.__getitem__, max_selections=len(CHART_COLORS),
    )
    if not selected:
        return

    fig = go.Figure()
    for (code, number), color in zip(selected, CHART_COLORS):
        history = all_data[all_data["country_code"].eq(code) & all_data["org_number"].eq(number)]
        annual = history.groupby("funding_year")["awarded_eur"].sum().reindex(YEARS)
        fig.add_scatter(
            x=list(YEARS), y=[float(value) if pd.notna(value) else None for value in annual],
            mode="lines+markers", name=options[(code, number)], line=dict(color=color),
            connectgaps=False, hovertemplate="€%{y:,.0f}",
        )
    fig.update_layout(
        xaxis=dict(title="Year", tickmode="array", tickvals=list(YEARS)),
        yaxis=dict(title="Awarded funding (€)", tickprefix="€"),
        hovermode="x unified", legend=dict(orientation="h", y=-0.25),
        margin=dict(t=20, r=20),
    )
    st.plotly_chart(fig, width="stretch")
    st.caption("The chart shows the full 2021–2025 history for the selected companies. Gaps indicate years without records.")


def about():
    st.title("About")
    st.markdown("""
Nordic BioFunding is a Technology Outreach project for sustainable bioprocesses bioengineering Master's degree. 
The vision of the project was to map out how much public funding is awarded to small companies working in biotechnology and health technology
across the Nordic countries, and visualize how that funding changes from year to year. It is also beneficial for the people working or looking to get into
the field to provide a tool to find and understand the financial side of startup and small businesses, as well as see where the money is. 
This dashboard covers Finland, Sweden, Norway and Denmark from 2021 to 2025 and focuses on
[EU-defined](https://eur-lex.europa.eu/EN/legal-content/summary/micro-small-and-medium-sized-enterprises-definition-and-scope.html)
micro and small enterprises.

### Biotech companies defined

The companies included are working in areas such as biotechnology, drug development,
diagnostics, medical devices, biomaterials and digital health. It also covered companies
developing technology to diagnose or treat diseases in fish. While adjacent to biotech, routine fish farming,
breeding, general aquaculture and medicinal plant cultivation, as well as material and chemical engineering and production companies 
fall outside the project’s scope. All of the companies included in this project went through both an automatic and a manual review.

### What affects public funding?

Getting public funding is rarely straightforward. The stage of the project, the timing
of funding calls and the company’s ability to cover part of the costs can all influence
what funding is available. A private loan or investment already in place can help a
company finance its share of a project, while existing repayments can limit what it can
afford to take on. Companies can also combine national funding with EU support. Programmes
such as [Horizon Europe](https://research-and-innovation.ec.europa.eu/funding/funding-opportunities/funding-programmes-and-open-calls/horizon-europe_en)
can support research and innovation directly, while
[InvestEU](https://investeu.europa.eu/investeu-programme/investeu-fund_en) can help companies
access financing through banks and other intermediaries.

Denmark is a good example of how funding outside the public sector can shape the picture.
The Novo Nordisk Foundation, which controls the Danish pharmaceutical company Novo Nordisk
through Novo Holdings, established the BioInnovation Institute to help life science startups
bring research to market. There is also foundation-backed support for early-stage biotech
companies in Denmark and that support reduces the need for public funding in some cases.
In others, it may help a startup get far enough to apply for a public grant. 

[Novo Nordisk ownership structure](https://www.novonordisk.com/about/corporate-governance.html) ·
[BioInnovation Institute](https://novonordiskfonden.dk/en/projects/bioinnovation-institute/)

### Where the figures come from

The dashboard uses published funding records from four organisations.

- Finland · [Business Finland](https://www.businessfinland.fi/en/)
- Sweden · [Vinnova](https://www.vinnova.se/en/)
- Norway · [Innovation Norway](https://www.innovasjonnorge.no/en)
- Denmark · [Innovation Fund Denmark](https://innovationsfonden.dk/en)

The map and company list show the amounts awarded in the records collected, in euros
and by award year. The organisations cover different programmes and funding instruments,
and the amount awarded can differ from what a company eventually receives. Keep those
differences in mind when comparing countries.

The [Eurostat](https://ec.europa.eu/eurostat/databrowser/view/gov_10a_main/default/table?lang=en)
figure on the front page gives a sense of the scale of government subsidies across all
sectors in the four countries. It uses a different measure from the awards shown on the map.
""")
    st.caption("Country boundaries from Natural Earth.")


st.navigation(
    [
        st.Page(overview, title="Overview", default=True),
        st.Page(companies, title="Companies", url_path="companies"),
        st.Page(about, title="About", url_path="about"),
    ],
    position="top",
).run()
