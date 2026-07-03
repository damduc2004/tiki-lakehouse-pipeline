{{ config(materialized='table') }}

with raw_data as (
    select *
    from iceberg.tiki_raw.tiki_products
),

processed_data as (
    select
        *,
        case
            when url_path like 'http%' then url_path
            else concat('https://tiki.vn/', url_path)
        end as product_url
    from raw_data
)

select
    cast(id as bigint) as product_id,
    cast(name as varchar) as product_name,
    cast(brand_name as varchar) as brand_name,

    json_extract_scalar(json_parse(visible_impression_info), '$.amplitude.category_l2_name') as category_name,
    json_extract_scalar(json_parse(visible_impression_info), '$.amplitude.primary_category_name') as primary_category_name,

    cast(price as bigint) as price,
    cast(original_price as bigint) as original_price,
    cast(discount as bigint) as discount,
    cast(discount_rate as double) as discount_rate,
    cast(rating_average as double) as rating_average,
    cast(review_count as bigint) as review_count,

    cast(json_extract_scalar(json_parse(quantity_sold), '$.value') as bigint) as quantity_sold,

    product_url,
    json_extract_scalar(json_parse(visible_impression_info), '$.amplitude.origin') as origin,
    url_path,
    extracted_at
from processed_data