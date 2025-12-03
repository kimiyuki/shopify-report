Shopify管理画面のレポート（ShopifyQL）をCLIから叩いて、手元で分析するためのツール群です。ブラウザの管理画面と同じ権限さえあれば、同じクエリをローカルで実行し、CSV/JSONとして保存できます。

## 特徴
- ShopifyQLのクエリファイルをCLIで実行し、結果をJSONとして取得
- 売上データと在庫APIを組み合わせた「在庫ウィークス」簡易レポートをCSV出力
- 出力は`out/`配下に保存され、リポジトリにはコミットされない（`.gitignore`設定済み）

## セットアップ
1. Python 3.14 以上を用意（`pyenv`等でインストール推奨）。
2. 依存ライブラリをインストール（例: `uv sync` あるいは `pip install -e .`).
3. `.env.example`をコピーして`.env`を作成し、Shopify管理画面にアクセスできるアプリの資格情報を設定:
   ```env
   SHOP_DOMAIN=your-store.myshopify.com
   SHOPIFY_ACCESS_TOKEN=shpat_xxx
   SHOPIFY_API_VERSION=2025-10  # 任意（未設定ならデフォルト）
   ```
   - `read_reports`スコープと顧客データLevel 2アクセスが必要です（ShopifyQL利用時）。

## 使い方
### 1) ShopifyQLをCLIで実行（管理画面レポート相当）
```bash
uv run python -m src.report --query src/queries/socialSessions.sql
```
- 引数`--query/-q`でShopifyQLファイルを指定。内容をそのまま`shopifyqlQuery`に渡し、JSONを標準出力します。
- クエリ構文の例やフィールド一覧は`docs/shopifyql.md`を参照してください。

### 2) 売上×在庫ウィークスの簡易レポート
```bash
uv run python -m src.sales_location --from 2025-09-01 --status any --max-pages 5
```
- Ordersを取得し、SKU単位の販売数から在庫日数（weeks）を推定します。
- CSVを`out/`配下にタイムスタンプ付きで保存します（例: `out/20251201-1950.csv` と `out/inv_weeks_df/...`).

## フォルダ構成メモ
- `src/report.py` … ShopifyQL実行用のCLI
- `src/sales_location.py` … 売上×在庫レポート生成CLI
- `src/queries/` … 例示クエリ（ShopifyQL）
- `docs/shopifyql.md` … ShopifyQLデータセットとクエリ例のメモ

## セキュリティ注意
- アクセストークンは`.env`にのみ保存し、Gitには含めません。
- 出力データは`out/`以下に残るので、公開リポジトリに含めないよう注意してください（`.gitignore`済み）。
