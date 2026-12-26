-- Restaurant statement: what each restaurant sold, what we keep, what we owe them.
-- The same file runs unchanged on Spark SQL, DuckDB and PostgreSQL.
-- Money is in integer cents, and there is no division, so every engine returns identical digits.
WITH period_orders AS (
    SELECT order_id, restaurant_id, subtotal_cents, commission_cents
    FROM orders
    WHERE order_date >= DATE '{from_date}' AND order_date < DATE '{to_date}'
      AND status = 'delivered'
),
sales AS (
    SELECT restaurant_id,
           count(*)              AS order_count,
           sum(subtotal_cents)   AS gross_cents,
           sum(commission_cents) AS commission_cents
    FROM period_orders
    GROUP BY restaurant_id
),
refunded AS (
    SELECT o.restaurant_id,
           count(*)            AS refund_count,
           sum(f.amount_cents) AS refund_cents
    FROM refunds f
    JOIN period_orders o ON o.order_id = f.order_id
    GROUP BY o.restaurant_id
),
dish_units AS (
    SELECT o.restaurant_id, i.dish_id, i.dish_name, sum(i.quantity) AS units
    FROM order_items i
    JOIN period_orders o ON o.order_id = i.order_id
    WHERE i.order_date >= DATE '{from_date}' AND i.order_date < DATE '{to_date}'
    GROUP BY o.restaurant_id, i.dish_id, i.dish_name
),
ranked_dishes AS (
    SELECT restaurant_id, dish_name, units,
           row_number() OVER (PARTITION BY restaurant_id ORDER BY units DESC, dish_id) AS rn
    FROM dish_units
)
SELECT r.restaurant_id,
       r.name                                                                    AS restaurant_name,
       r.city,
       s.order_count,
       s.gross_cents,
       s.commission_cents,
       coalesce(f.refund_count, 0)                                               AS refund_count,
       coalesce(f.refund_cents, 0)                                               AS refund_cents,
       s.gross_cents - s.commission_cents - coalesce(f.refund_cents, 0)          AS payout_cents,
       d.dish_name                                                               AS top_dish,
       d.units                                                                   AS top_dish_units,
       -- row_number, not rank(): aurora_analytics cannot push rank() down, and one such call
       -- sends every join and sort in this query back to Postgres (about 5x slower when measured)
       row_number() OVER (PARTITION BY r.city ORDER BY s.gross_cents DESC, r.restaurant_id) AS rank_in_city
FROM sales s
JOIN restaurants r        ON r.restaurant_id = s.restaurant_id
LEFT JOIN refunded f      ON f.restaurant_id = s.restaurant_id
LEFT JOIN ranked_dishes d ON d.restaurant_id = s.restaurant_id AND d.rn = 1
ORDER BY r.restaurant_id
