from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
from typing import Iterable

import pandas as pd
from trino.dbapi import connect


DEFAULT_HOST = "localhost"
DEFAULT_PORT = 8080
DEFAULT_USER = "admin"
DEFAULT_CATALOG = "iceberg"
DEFAULT_SCHEMA = "tiki_gold"
DEFAULT_OUTPUT = Path("reports") / "tiki_dashboard.html"


def read_trino_table(
    table_name: str,
    host: str,
    port: int,
    user: str,
    catalog: str,
    schema: str,
) -> pd.DataFrame:
    conn = connect(
        host=host,
        port=port,
        user=user,
        catalog=catalog,
        schema=schema,
    )
    query = f"select * from {catalog}.{schema}.{table_name}"
    return pd.read_sql(query, conn)


def format_number(value: float | int | None) -> str:
    if pd.isna(value):
        return "-"

    value = float(value)
    sign = "-" if value < 0 else ""
    value = abs(value)

    if value >= 1_000_000_000:
        return f"{sign}{value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"{sign}{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{sign}{value / 1_000:.1f}K"
    if value.is_integer():
        return f"{sign}{value:.0f}"
    return f"{sign}{value:.2f}"


def format_currency(value: float | int | None) -> str:
    formatted = format_number(value)
    if formatted == "-":
        return formatted
    return f"{formatted} VND"


def top_rows(df: pd.DataFrame, sort_col: str, top_n: int = 10) -> pd.DataFrame:
    return df.dropna(subset=[sort_col]).sort_values(sort_col, ascending=False).head(top_n)


def svg_bar_chart(
    df: pd.DataFrame,
    label_col: str,
    value_col: str,
    color: str,
    top_n: int = 10,
) -> str:
    chart_df = top_rows(df[[label_col, value_col]].copy(), value_col, top_n=top_n)
    if chart_df.empty:
        return '<div class="empty">No data</div>'

    max_value = float(chart_df[value_col].max()) or 1.0
    rows: list[str] = []

    for _, row in chart_df.iterrows():
        label = escape(str(row[label_col]))
        value = float(row[value_col])
        width = max(2.0, value / max_value * 100)
        rows.append(
            f"""
            <div class="bar-row">
              <div class="bar-label" title="{label}">{label}</div>
              <div class="bar-track">
                <div class="bar-fill" style="width:{width:.2f}%; background:{color};"></div>
              </div>
              <div class="bar-value">{format_number(value)}</div>
            </div>
            """
        )

    return "\n".join(rows)


def svg_scatter_category_price_rating(df: pd.DataFrame) -> str:
    chart_df = (
        df[["category_name", "avg_price", "avg_rating", "product_count"]]
        .dropna()
        .sort_values("product_count", ascending=False)
        .head(15)
    )
    if chart_df.empty:
        return '<div class="empty">No data</div>'

    width = 760
    height = 360
    pad_left = 70
    pad_right = 30
    pad_top = 30
    pad_bottom = 55

    min_price = float(chart_df["avg_price"].min())
    max_price = float(chart_df["avg_price"].max())
    min_rating = min(0.0, float(chart_df["avg_rating"].min()))
    max_rating = max(5.0, float(chart_df["avg_rating"].max()))
    max_count = float(chart_df["product_count"].max()) or 1.0

    def scale_x(value: float) -> float:
        if max_price == min_price:
            return width / 2
        return pad_left + (value - min_price) / (max_price - min_price) * (width - pad_left - pad_right)

    def scale_y(value: float) -> float:
        if max_rating == min_rating:
            return height / 2
        return height - pad_bottom - (value - min_rating) / (max_rating - min_rating) * (height - pad_top - pad_bottom)

    points: list[str] = []
    for _, row in chart_df.iterrows():
        x = scale_x(float(row["avg_price"]))
        y = scale_y(float(row["avg_rating"]))
        radius = 5 + float(row["product_count"]) / max_count * 14
        title = escape(
            f"{row['category_name']} | price={format_currency(row['avg_price'])} | "
            f"rating={float(row['avg_rating']):.2f} | products={format_number(row['product_count'])}"
        )
        points.append(
            f"""
            <g class="scatter-point">
              <title>{title}</title>
              <circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="#d1495b" opacity="0.72" stroke="#ffffff" stroke-width="1.5"></circle>
            </g>
            """
        )

    return f"""
    <svg class="scatter" viewBox="0 0 {width} {height}" role="img" aria-label="Category price versus rating">
      <line x1="{pad_left}" y1="{height - pad_bottom}" x2="{width - pad_right}" y2="{height - pad_bottom}" class="axis"></line>
      <line x1="{pad_left}" y1="{pad_top}" x2="{pad_left}" y2="{height - pad_bottom}" class="axis"></line>
      <text x="{width / 2:.1f}" y="{height - 12}" class="axis-label">Average price</text>
      <text x="18" y="{height / 2:.1f}" class="axis-label rotate">Average rating</text>
      <text x="{pad_left}" y="{height - 34}" class="tick">{format_currency(min_price)}</text>
      <text x="{width - pad_right - 90}" y="{height - 34}" class="tick">{format_currency(max_price)}</text>
      <text x="26" y="{scale_y(min_rating):.1f}" class="tick">{min_rating:.1f}</text>
      <text x="26" y="{scale_y(max_rating):.1f}" class="tick">{max_rating:.1f}</text>
      {''.join(points)}
    </svg>
    <p class="chart-note">Hover each bubble to see category, average price, rating, and product count.</p>
    """


def table_html(
    df: pd.DataFrame,
    columns: Iterable[str],
    numeric_columns: set[str],
    top_n: int = 10,
) -> str:
    rows = []
    table_df = df[list(columns)].head(top_n)

    for _, row in table_df.iterrows():
        cells = []
        for column in columns:
            value = row[column]
            if column in numeric_columns:
                display = format_number(value)
                css_class = "num"
            else:
                display = escape(str(value))
                css_class = ""
            cells.append(f'<td class="{css_class}">{display}</td>')
        rows.append(f"<tr>{''.join(cells)}</tr>")

    headers = "".join(f"<th>{escape(column)}</th>" for column in columns)
    return f"""
    <div class="table-wrap">
    <table>
      <thead><tr>{headers}</tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    </div>
    """


def metric_card(title: str, value: str, subtitle: str) -> str:
    return f"""
    <article class="metric">
      <span>{escape(title)}</span>
      <strong>{escape(value)}</strong>
      <small>{escape(subtitle)}</small>
    </article>
    """


def render_dashboard_html(brand_df: pd.DataFrame, category_df: pd.DataFrame) -> str:
    total_products = int(brand_df["product_count"].sum()) if "product_count" in brand_df else 0
    total_revenue = float(brand_df["estimated_revenue"].sum()) if "estimated_revenue" in brand_df else 0.0
    total_sold = float(brand_df["total_quantity_sold"].sum()) if "total_quantity_sold" in brand_df else 0.0
    avg_rating = float(
        brand_df["avg_rating"].mul(brand_df["product_count"]).sum() / brand_df["product_count"].sum()
    )

    brand_by_revenue = top_rows(brand_df, "estimated_revenue", top_n=10)
    category_by_revenue = top_rows(category_df, "estimated_revenue", top_n=10)
    brand_by_sold = top_rows(brand_df, "total_quantity_sold", top_n=10)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Tiki Beauty & Health Dashboard</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --panel: #ffffff;
      --ink: #1f2933;
      --muted: #697586;
      --line: #d9e1ea;
      --blue: #2878b5;
      --green: #2a9d8f;
      --red: #d1495b;
    }}

    * {{ box-sizing: border-box; }}

    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: Inter, Segoe UI, Arial, sans-serif;
      line-height: 1.45;
    }}

    header {{
      padding: 26px 32px 18px;
      background: #ffffff;
      border-bottom: 1px solid var(--line);
    }}

    h1, h2 {{
      margin: 0;
      letter-spacing: 0;
    }}

    h1 {{ font-size: 26px; }}
    h2 {{ font-size: 17px; margin-bottom: 16px; }}

    header p {{
      margin: 6px 0 0;
      color: var(--muted);
    }}

    main {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 24px;
    }}

    .metrics {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}

    .metric, .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
    }}

    .metric {{
      padding: 16px;
      min-height: 104px;
    }}

    .metric span, .metric small {{
      display: block;
      color: var(--muted);
      font-size: 13px;
    }}

    .metric strong {{
      display: block;
      margin: 10px 0 4px;
      font-size: 24px;
      line-height: 1.15;
      overflow-wrap: anywhere;
    }}

    .grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
      margin-bottom: 18px;
    }}

    .panel {{
      padding: 18px;
      overflow: hidden;
    }}

    .bar-row {{
      display: grid;
      grid-template-columns: minmax(140px, 220px) minmax(120px, 1fr) 76px;
      gap: 12px;
      align-items: center;
      min-height: 30px;
      margin: 8px 0;
    }}

    .bar-label {{
      color: var(--ink);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-size: 13px;
    }}

    .bar-track {{
      height: 13px;
      background: #edf1f5;
      border-radius: 999px;
      overflow: hidden;
    }}

    .bar-fill {{
      height: 100%;
      border-radius: 999px;
    }}

    .bar-value, .num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
    }}

    .bar-value {{
      color: var(--muted);
      font-size: 13px;
    }}

    .scatter {{
      display: block;
      width: 100%;
      height: auto;
      background: #fbfcfd;
      border: 1px solid var(--line);
      border-radius: 8px;
    }}

    .scatter-point circle {{
      transition: opacity 120ms ease, stroke-width 120ms ease;
    }}
    .scatter-point:hover circle {{
      opacity: 0.95;
      stroke-width: 3;
    }}

    .axis {{ stroke: #9aa7b3; stroke-width: 1; }}
    .axis-label, .tick {{ fill: #52606d; font-size: 12px; }}
    .rotate {{ transform: rotate(-90deg); transform-origin: 18px center; }}

    .chart-note {{
      margin: 10px 0 0;
      color: var(--muted);
      font-size: 12px;
    }}

    .table-grid {{
      grid-template-columns: 1fr;
    }}

    .table-wrap {{
      width: 100%;
      overflow-x: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
    }}

    table {{
      width: 100%;
      border-collapse: collapse;
      min-width: 760px;
      font-size: 13px;
    }}

    th, td {{
      padding: 10px 12px;
      border-bottom: 1px solid var(--line);
      text-align: left;
      vertical-align: middle;
    }}

    th {{
      color: var(--muted);
      font-weight: 600;
      background: #fbfcfd;
    }}

    td:first-child {{
      max-width: 260px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}

    .empty {{
      color: var(--muted);
      padding: 18px;
      border: 1px dashed var(--line);
      border-radius: 8px;
    }}

    @media (max-width: 900px) {{
      header {{ padding: 22px 18px 14px; }}
      main {{ padding: 16px; }}
      .metrics, .grid {{ grid-template-columns: 1fr; }}
      .bar-row {{ grid-template-columns: 120px minmax(80px, 1fr) 64px; }}
    }}

    @media (max-width: 560px) {{
      h1 {{ font-size: 22px; }}
      .metric strong {{ font-size: 21px; }}
      .bar-row {{
        grid-template-columns: 1fr 58px;
        gap: 8px;
      }}
      .bar-label {{
        grid-column: 1 / -1;
        white-space: normal;
      }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>Tiki Beauty & Health Dashboard</h1>
    <p>Gold marts from Trino/Iceberg: brand and category performance.</p>
  </header>

  <main>
    <section class="metrics">
      {metric_card("Products", format_number(total_products), "Rows across brand mart")}
      {metric_card("Estimated revenue", format_currency(total_revenue), "price x quantity_sold")}
      {metric_card("Quantity sold", format_number(total_sold), "Total reported sold units")}
      {metric_card("Average rating", f"{avg_rating:.2f}", "Weighted by product_count")}
    </section>

    <section class="grid">
      <article class="panel">
        <h2>Top Brands by Estimated Revenue</h2>
        {svg_bar_chart(brand_by_revenue, "brand_name", "estimated_revenue", "var(--blue)")}
      </article>

      <article class="panel">
        <h2>Top Brands by Quantity Sold</h2>
        {svg_bar_chart(brand_by_sold, "brand_name", "total_quantity_sold", "var(--green)")}
      </article>
    </section>

    <section class="grid">
      <article class="panel">
        <h2>Top Categories by Estimated Revenue</h2>
        {svg_bar_chart(category_by_revenue, "category_name", "estimated_revenue", "var(--red)")}
      </article>

      <article class="panel">
        <h2>Category Price vs Rating</h2>
        {svg_scatter_category_price_rating(category_df)}
      </article>
    </section>

    <section class="grid table-grid">
      <article class="panel">
        <h2>Brand Detail</h2>
        {table_html(
            brand_by_revenue,
            columns=["brand_name", "product_count", "avg_price", "avg_rating", "total_quantity_sold", "estimated_revenue"],
            numeric_columns={"product_count", "avg_price", "avg_rating", "total_quantity_sold", "estimated_revenue"},
        )}
      </article>

      <article class="panel">
        <h2>Category Detail</h2>
        {table_html(
            category_by_revenue,
            columns=["category_name", "product_count", "avg_price", "avg_rating", "total_quantity_sold", "estimated_revenue"],
            numeric_columns={"product_count", "avg_price", "avg_rating", "total_quantity_sold", "estimated_revenue"},
        )}
      </article>
    </section>
  </main>
</body>
</html>
"""


def build_dashboard(
    host: str,
    port: int,
    user: str,
    catalog: str,
    schema: str,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    brand_df = read_trino_table(
        "mart_brand_performance",
        host=host,
        port=port,
        user=user,
        catalog=catalog,
        schema=schema,
    )
    category_df = read_trino_table(
        "mart_category_performance",
        host=host,
        port=port,
        user=user,
        catalog=catalog,
        schema=schema,
    )

    html = render_dashboard_html(brand_df=brand_df, category_df=category_df)
    output_path.write_text(html, encoding="utf-8")
    print(f"Dashboard saved to: {output_path.resolve()}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build an HTML dashboard from Trino/Iceberg marts.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--catalog", default=DEFAULT_CATALOG)
    parser.add_argument("--schema", default=DEFAULT_SCHEMA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    build_dashboard(
        host=args.host,
        port=args.port,
        user=args.user,
        catalog=args.catalog,
        schema=args.schema,
        output_path=args.output,
    )


if __name__ == "__main__":
    main()
