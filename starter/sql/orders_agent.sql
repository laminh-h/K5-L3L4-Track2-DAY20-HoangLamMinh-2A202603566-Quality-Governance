CREATE OR REPLACE VIEW serving.orders_agent AS
SELECT o.order_id, c.region, o.status AS order_status, o.amount_vnd,
       CASE WHEN c.email LIKE '%_@_%'
            THEN left(c.email, 1) || '***@' || regexp_extract(c.email, '@([^@]+)$', 1)
       END AS masked_email,
       o.delivery_note AS delivery_note
FROM silver.orders o
JOIN customers c USING (customer_id)
