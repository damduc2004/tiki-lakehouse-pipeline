select
    product_id,
    extracted_at,
    count(*) as row_count
from {{ ref('stg_tiki_lam_dep_suc_khoe') }}
group by product_id, extracted_at
having count(*) > 1
