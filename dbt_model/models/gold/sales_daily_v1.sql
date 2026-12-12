{{
  config(
    materialized='table',
    contract={'enforced': true},
  )
}}
/*
  GOLD: sales_daily_v1
  ----------
  Public daily sales summary mart (contract-enforced).
  No customer or staff identifiers — safe for broader reporting consumers.
*/
select
    f.date_key,
    f.location_key,
    f.channel,
    sum(f.revenue_ex_gst) as net_revenue_ex_gst,
    sum(f.revenue_ex_gst) - sum(f.product_cost_ex_gst) as gross_margin,
    count(
        distinct case
            when not f.is_return
            then f.source_system || '-' || f.transaction_id
        end
    ) as sale_transactions
from {{ ref('fact_sales') }} as f
group by 1, 2, 3
