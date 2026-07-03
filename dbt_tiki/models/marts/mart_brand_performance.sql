{{ config(materialized='table') }}

select
    brand_name,
    count(*) as product_count,
    avg(price) as avg_price,
    avg(rating_average) as avg_rating,
    sum(review_count) as total_reviews,
    sum(quantity_sold) as total_quantity_sold,
    sum(price * quantity_sold) as estimated_revenue
from {{ ref('stg_tiki_lam_dep_suc_khoe') }}
group by brand_name
order by estimated_revenue desc