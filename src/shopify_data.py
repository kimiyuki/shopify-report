"""Shopifyレポート用のデータ取得・集計ユーティリティ。

NotebookやCLIから共通で使う想定。
"""

import os
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse, parse_qs

import pandas as pd
import requests

# .env 読み込み（python-dotenv がある場合のみ）
ROOT = Path(__file__).resolve().parents[1]
try:  # optional dependency
    from dotenv import load_dotenv  # type: ignore
except ModuleNotFoundError:  # pragma: no cover
    load_dotenv = None

if load_dotenv:
    load_dotenv(ROOT / ".env")

# ============================
# 1. 設定
# ============================
# .env などで設定しておく想定。デフォルトはコメントを参考にして上書きしてください。
SHOP_DOMAIN = os.getenv("SHOP_DOMAIN", "your-store.myshopify.com")
API_VERSION = os.getenv("SHOPIFY_API_VERSION", os.getenv("API_VERSION", "2024-01"))
ACCESS_TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN", "YOUR_ACCESS_TOKEN_HERE")

BASE_URL = f"https://{SHOP_DOMAIN}/admin/api/{API_VERSION}"
print(f"Shopify API Base URL: {BASE_URL}")

HEADERS = {
    "X-Shopify-Access-Token": ACCESS_TOKEN,
    "Content-Type": "application/json",
}


# ============================
# 2. 共通: ページネーション付き GET
# ============================
def _extract_next_page_info(link_header: Optional[str]) -> Optional[str]:
    """Linkヘッダから page_info を抜き出す。"""
    if not link_header:
        return None
    parts = link_header.split(",")
    for part in parts:
        part = part.strip()
        if 'rel="next"' in part:
            url_part = part.split(";")[0].strip().strip("<>")
            parsed = urlparse(url_part)
            qs = parse_qs(parsed.query)
            return qs.get("page_info", [None])[0]
    return None


def shopify_get_collection(
    path: str,
    root_key: str,
    params: Optional[dict] = None,
    limit: int = 250,
    max_pages: Optional[int] = None,
) -> List[dict]:
    """Shopify REST Admin API から配列リソースを全部取るための共通関数。"""
    url = f"{BASE_URL}{path}"
    params = dict(params or {})
    params["limit"] = limit

    items: list[dict] = []
    page_count = 0

    while True:
        resp = requests.get(url, headers=HEADERS, params=params)
        resp.raise_for_status()

        data = resp.json()
        page_items = data.get(root_key, [])
        items.extend(page_items)

        link_header = resp.headers.get("Link")
        next_page_info = _extract_next_page_info(link_header)
        page_count += 1

        if not next_page_info:
            break
        if max_pages is not None and page_count >= max_pages:
            break

        params = {"limit": limit, "page_info": next_page_info}

    return items


# ============================
# 3. 基本データ取得関数
# ============================
def fetch_orders_df(
    created_at_min: Optional[str] = None,
    created_at_max: Optional[str] = None,
    status: str = "any",
    financial_status: Optional[str] = "paid",
    max_pages: Optional[int] = None,
) -> pd.DataFrame:
    """
    Ordersをフルで取得して DataFrame にする。
    日付は ISO8601 文字列でも "YYYY-MM-DD" でもOK。
    """
    params: dict = {"status": status}
    if financial_status:
        params["financial_status"] = financial_status
    if created_at_min:
        params["created_at_min"] = created_at_min
    if created_at_max:
        params["created_at_max"] = created_at_max

    orders = shopify_get_collection(
        "/orders.json",
        root_key="orders",
        params=params,
        max_pages=max_pages,
    )

    if not orders:
        return pd.DataFrame()

    df = pd.json_normalize(orders, sep=".")
    for col in ["created_at", "processed_at", "closed_at", "updated_at"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col])
    return df


def fetch_order_lines_df(orders_df: pd.DataFrame) -> pd.DataFrame:
    """Order DataFrame から line_items を展開して SKU単位にする。"""
    rows: list[dict] = []

    for _, order in orders_df.iterrows():
        line_items = order.get("line_items", [])
        if isinstance(line_items, float):  # NaNガード
            continue

        base = {
            "order_id": order.get("id"),
            "order_name": order.get("name"),
            "order_created_at": order.get("created_at"),
            "order_currency": order.get("currency"),
            "order_customer_id": order.get("customer.id"),
        }

        for li in line_items:
            row = base.copy()
            row.update(
                {
                    "line_item_id": li.get("id"),
                    "product_id": li.get("product_id"),
                    "variant_id": li.get("variant_id"),
                    "sku": li.get("sku"),
                    "title": li.get("title"),
                    "variant_title": li.get("variant_title"),
                    "quantity": li.get("quantity", 0),
                    "price": float(li.get("price", 0.0)),
                    "fulfillable_quantity": li.get("fulfillable_quantity", 0),
                    "grams": li.get("grams", 0),
                    "inventory_item_id": li.get("inventory_item_id"),
                }
            )
            rows.append(row)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["order_created_at"] = pd.to_datetime(df["order_created_at"])
    return df


def fetch_products_variants_df(max_pages: Optional[int] = None) -> pd.DataFrame:
    """Products と Variants をまとめたDFを作る（variant単位）。"""
    products = shopify_get_collection(
        "/products.json",
        root_key="products",
        params={"status": "active"},
        max_pages=max_pages,
    )
    if not products:
        return pd.DataFrame()

    rows: list[dict] = []
    for p in products:
        base = {
            "product_id": p.get("id"),
            "product_title": p.get("title"),
            "product_type": p.get("product_type"),
            "product_vendor": p.get("vendor"),
            "product_handle": p.get("handle"),
            "product_tags": p.get("tags"),
        }
        for v in p.get("variants", []):
            row = base.copy()
            row.update(
                {
                    "variant_id": v.get("id"),
                    "sku": v.get("sku"),
                    "inventory_item_id": v.get("inventory_item_id"),
                    "variant_title": v.get("title"),
                    "option1": v.get("option1"),
                    "option2": v.get("option2"),
                    "option3": v.get("option3"),
                    "price": float(v.get("price", 0.0)),
                    "compare_at_price": (
                        float(v["compare_at_price"])
                        if v.get("compare_at_price") is not None
                        else None
                    ),
                }
            )
            rows.append(row)

    return pd.DataFrame(rows)


def fetch_locations_df() -> pd.DataFrame:
    """ロケーション情報を取得。"""
    locations = shopify_get_collection(
        "/locations.json",
        root_key="locations",
        params={},
        max_pages=None,
    )
    return pd.json_normalize(locations, sep=".") if locations else pd.DataFrame()


def fetch_inventory_levels_df(
    location_ids: Optional[List[int]] = None,
    max_pages: Optional[int] = None,
) -> pd.DataFrame:
    """InventoryLevels を取得。location_ids で絞り込み可。"""
    params: dict = {}
    if location_ids:
        params["location_ids"] = ",".join(str(i) for i in location_ids)

    inv_levels = shopify_get_collection(
        "/inventory_levels.json",
        root_key="inventory_levels",
        params=params,
        max_pages=max_pages,
    )
    if not inv_levels:
        return pd.DataFrame()
    return pd.json_normalize(inv_levels, sep=".")


# ============================
# 4. 在庫週数などのラフ指標計算
# ============================
def compute_inventory_weeks(
    order_lines_df: pd.DataFrame,
    inventory_levels_df: pd.DataFrame,
    lookback_days: int = 56,
) -> pd.DataFrame:
    """
    めちゃくちゃラフな「在庫週数」を計算する。

    - order_lines_df: fetch_order_lines_df の結果
      必須列: ["inventory_item_id", "order_created_at", "quantity"]
    - inventory_levels_df: fetch_inventory_levels_df の結果
      必須列: ["inventory_item_id", "available"]

    NOTE:
      ・チャネル/ロケーションまたぎは、inventory_item_id単位で合算。
      ・ゼロ売上のSKUは在庫週数を None にする。
    """
    if order_lines_df.empty or inventory_levels_df.empty:
        raise ValueError("order_lines_df / inventory_levels_df のどちらかが空。")

    max_date = order_lines_df["order_created_at"].max()
    cutoff = max_date - pd.Timedelta(days=lookback_days)
    recent = order_lines_df[order_lines_df["order_created_at"] >= cutoff].copy()

    sales = (
        recent.groupby("inventory_item_id", as_index=False)["quantity"]
        .sum()
        .rename(columns={"quantity": "units_sold"})
    )
    sales["avg_per_day"] = sales["units_sold"] / lookback_days
    sales["avg_per_week"] = sales["avg_per_day"] * 7

    inv = (
        inventory_levels_df.groupby("inventory_item_id", as_index=False)["available"]
        .sum()
        .rename(columns={"available": "current_available"})
    )

    df = pd.merge(inv, sales, on="inventory_item_id", how="left")
    df["avg_per_week"] = df["avg_per_week"].fillna(0.0)

    def _inv_weeks(row):
        rate = row["avg_per_week"]
        if rate <= 0:
            return None
        return row["current_available"] / rate

    df["inventory_weeks"] = df.apply(_inv_weeks, axis=1)
    df["dead_stock_flag"] = (df["avg_per_week"] == 0) & (df["current_available"] > 0)

    return df.sort_values("inventory_weeks", ascending=False)


__all__ = [
    "SHOP_DOMAIN",
    "API_VERSION",
    "ACCESS_TOKEN",
    "fetch_orders_df",
    "fetch_order_lines_df",
    "fetch_products_variants_df",
    "fetch_locations_df",
    "fetch_inventory_levels_df",
    "compute_inventory_weeks",
]
