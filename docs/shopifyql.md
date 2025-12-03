# ShopifyQLの`FROM`候補と代表的クエリ集（2025-12-02時点）

## 現在公式に案内されているデータセット
- `orders` — 注文の値と件数を扱う主力データセット。2018-08-01以降の注文が1行1注文で格納。citeturn1search1  
- `products` — 商品のパフォーマンスを扱うデータセット。商品別の売上・在庫指標を集計できる。citeturn1search0  
- `payment_attempts` — 決済トライの成功／失敗状況を扱うデータセット。citeturn1search4  

> 補足: 一部ドキュメントやサンプルでは`sales`データセットが使用されていますが、公式の「Datasets」一覧には未掲載です。以前廃止報告があったものの、その後のAdmin APIサンプルでは利用例が継続しているため、組織ポリシーで禁止されていないかを確認しつつ使用してください。citeturn1search2turn0search4

### 在庫（inventory）データセットは？
- 2023-08-07にShopifyQL Notebooksから正式に削除され、APIエンドポイントも停止予定と告知されています。citeturn0search0turn1search0  
- 現時点（2025-12-02）で公開されているShopifyQL APIのデータセット一覧にinventoryは含まれていません。citeturn2search8  
- 代替手段  
  - 管理画面の「在庫レポート」や「在庫調整履歴」を利用。citeturn1search1  
  - 在庫API（GraphQL Admin APIの`InventoryLevel`/`InventoryItem`）でロケーション別在庫を取得し、自前で集計する。  
  - ShopifyQLで売上×在庫を組みたい場合は、ShopifyQLでは売上データだけを取得し、在庫は別途APIでpullして外部（Pandas/BI）で結合するのが現実解。  

## 代表的クエリ例

### ordersデータセット
- 月次のネット売上  
  ```sql
  FROM orders
  SHOW sum(net_sales) AS monthly_net_sales
  GROUP BY month
  SINCE -3m
  ORDER BY month
  ```
  月単位の売上推移。元データは1行1注文なので集計関数（例: `sum`）が必須。citeturn1search1

- 日次の注文数（折れ線グラフ向け）  
  ```sql
  FROM orders
  VISUALIZE sum(orders) AS orders
  TYPE line
  GROUP BY day
  SINCE last_month
  UNTIL yesterday
  LIMIT 100
  ```
  可視化指定に`VISUALIZE ... TYPE line`を使用。citeturn1search1

### productsデータセット
- 過去90日間のトップ10商品（総売上順）  
  ```sql
  FROM products
  SHOW sum(gross_sales) AS total_gross_sales, product_title
  GROUP BY product_title
  SINCE -3m
  ORDER BY total_gross_sales DESC
  LIMIT 10
  ```
  商品タイトル別に総売上を集計し上位10件を取得。citeturn1search0

- カテゴリ別の平均販売単価  
  ```sql
  FROM products
  SHOW avg(price) AS avg_price, product_type
  GROUP BY product_type
  SINCE -6m
  ORDER BY avg_price DESC
  ```
  商品タイプ（カテゴリ）ごとの平均価格を比較。

### payment_attemptsデータセット
- 直近30日間の決済成功率（日次)  
  ```sql
  FROM payment_attempts
  SHOW sum(successful) AS successes,
       sum(attempts) AS attempts,
       successes / attempts AS success_rate
  GROUP BY day
  SINCE -30d
  ORDER BY day
  ```
  決済リトライ状況の健全性を可視化。citeturn1search4

### salesデータセット（利用可否に注意）
- 月次総売上  
  ```sql
  FROM sales
  SHOW total_sales
  GROUP BY month
  SINCE -6m
  ORDER BY month
  ```
  Admin APIの公式サンプルと同等。環境によっては`TABLE_NOT_FOUND`やアクセス拒否になる場合があります。citeturn0search4

## クエリ記述の基本ルール
1. `FROM`と`SHOW`は必須。以降は `WHERE → GROUP BY → TIMESERIES → WITH ... → HAVING → SINCE/UNTIL or DURING → COMPARE TO → ORDER BY → LIMIT → VISUALIZE/TYPE` の順で記述。citeturn0search5  
2. `WHERE`の値はシングルクォートで囲む（例: `WHERE sales_channel = 'online store'`）。citeturn0search2  
3. 時系列集計は`GROUP BY day/month`または`TIMESERIES day`を使用。`LIMIT`未指定時はデフォルト1000行。citeturn0search2  

## アクセス権の注意点
`shopifyqlQuery`をAdmin APIで使うには、アプリに`read_reports`スコープと顧客データのLevel 2アクセスが必要です。権限不足の場合はGraphQLエラー`ACCESS_DENIED`が返ります。citeturn0search4

## 使い分けのヒント
- 売上・注文数のトレンド → `orders`
- 商品別の貢献度や在庫連動した販売実績 → `products`
- 決済成功率・失敗原因の分析 → `payment_attempts`
- 既存サンプル互換／単純な売上合計 → `sales`（利用可能な環境のみ）
