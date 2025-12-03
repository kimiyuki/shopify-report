FROM sessions
  SHOW sessions
  WHERE referrer_source = 'social'
  GROUP BY referrer_name WITH TOTALS, PERCENT_CHANGE
  DURING last_week
  COMPARE TO previous_period
  ORDER BY sessions DESC
  LIMIT 1000
VISUALIZE sessions TYPE horizontal_bar
