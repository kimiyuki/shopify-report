FROM inventory
  SHOW ending_inventory_units, ending_inventory_value
  WHERE inventory_is_tracked = true
  GROUP BY product_title, product_variant_title, product_variant_sku,
    inventory_item_cost WITH TOTALS, PERCENT_CHANGE
  SINCE startOfMonth(-1m) UNTIL endOfMonth(-1m)
  ORDER BY product_title ASC
  LIMIT 10

