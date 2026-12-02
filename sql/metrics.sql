-- Run through DuckDB by src/analysis.py. Raw table: experiment_raw

-- 1. Clean: one row per user (the logging bug duplicated some rows)
CREATE OR REPLACE VIEW users AS
SELECT DISTINCT * FROM experiment_raw;

-- 2. Sample-ratio check input: users per variant
CREATE OR REPLACE VIEW srm_counts AS
SELECT variant, COUNT(*) AS n
FROM users
GROUP BY variant;

-- 3. Primary and guardrail metrics by variant
CREATE OR REPLACE VIEW metrics_by_variant AS
SELECT
    variant,
    COUNT(*)                         AS n,
    SUM(activated_7d)                AS activated,
    AVG(activated_7d)                AS activation_rate,
    SUM(support_ticket_7d)           AS tickets,
    AVG(support_ticket_7d)           AS ticket_rate,
    SUM(d30_retained)                AS retained,
    AVG(d30_retained)                AS d30_rate
FROM users
GROUP BY variant
ORDER BY variant;

-- 4. Segment cut (platform)
CREATE OR REPLACE VIEW metrics_by_platform AS
SELECT
    platform,
    variant,
    COUNT(*)          AS n,
    SUM(activated_7d) AS activated,
    AVG(activated_7d) AS activation_rate
FROM users
GROUP BY platform, variant
ORDER BY platform, variant;

-- 5. Balance check: is randomisation balanced on channel?
CREATE OR REPLACE VIEW balance_channel AS
SELECT
    channel,
    COUNT(*) FILTER (WHERE variant = 'control')   AS control_n,
    COUNT(*) FILTER (WHERE variant = 'treatment') AS treatment_n
FROM users
GROUP BY channel
ORDER BY channel;

-- 6. Daily activation (novelty / drift check)
CREATE OR REPLACE VIEW daily_rate AS
SELECT
    signup_date,
    variant,
    COUNT(*)          AS n,
    AVG(activated_7d) AS activation_rate
FROM users
GROUP BY signup_date, variant
ORDER BY signup_date, variant;
