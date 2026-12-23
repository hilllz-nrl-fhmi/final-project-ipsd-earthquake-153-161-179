WITH counts(table_name, expected_records, actual_records) AS (
    SELECT 'fact_earthquakes', 132582, COUNT(*) FROM public.fact_earthquakes
    UNION ALL SELECT 'summary_magnitude', 4, COUNT(*) FROM public.summary_magnitude
    UNION ALL SELECT 'summary_depth', 3, COUNT(*) FROM public.summary_depth
    UNION ALL SELECT 'summary_daily', 365, COUNT(*) FROM public.summary_daily
    UNION ALL SELECT 'summary_hourly', 8760, COUNT(*) FROM public.summary_hourly
    UNION ALL SELECT 'summary_region', 298, COUNT(*) FROM public.summary_region
    UNION ALL SELECT 'quarantine_earthquakes', 7542, COUNT(*) FROM public.quarantine_earthquakes
    UNION ALL SELECT 'pipeline_run_audit', 3, COUNT(*) FROM public.pipeline_run_audit
)
SELECT *, actual_records - expected_records AS difference,
       CASE WHEN actual_records = expected_records THEN 'PASS' ELSE 'REVIEW' END AS status
FROM counts ORDER BY table_name;

-- 02. Bukti jumlah baris dan nol duplikasi setelah re-run (tahap 8 dan 10).
-- Simpan output sebelum dan sesudah re-run untuk membuktikan konsistensi.
-- Keunikan ID saja tidak membuktikan kesamaan seluruh nilai antar-eksekusi.
SELECT COUNT(*) AS total_records,
       COUNT(DISTINCT event_id) AS unique_event_ids,
       COUNT(*) - COUNT(DISTINCT event_id) AS duplicate_records,
       COUNT(*) FILTER (WHERE btrim(event_id) = '') AS empty_ids,
       CASE WHEN COUNT(*) > 0 AND COUNT(*) = COUNT(DISTINCT event_id)
                 AND bool_and(btrim(event_id) <> '')
            THEN 'PASS' ELSE 'REVIEW' END AS status
FROM public.fact_earthquakes;

-- 03. Cakupan tahunan dan KPI. Batas akhir 13 Desember 2026 tidak termasuk.
-- Nilai outside_window dihitung terhadap seluruh fact table.
WITH bounds AS (
    SELECT TIMESTAMPTZ '2025-12-13 00:00:00+00' AS lo,
           TIMESTAMPTZ '2026-12-13 00:00:00+00' AS hi
)
SELECT MIN(event_time_utc) AT TIME ZONE 'UTC' AS earliest_event_utc,
       MAX(event_time_utc) AT TIME ZONE 'UTC' AS latest_event_utc,
       COUNT(*) FILTER (WHERE event_time_utc < lo OR event_time_utc >= hi) AS outside_window,
       COUNT(DISTINCT event_date) AS active_days,
       COUNT(DISTINCT region) AS total_regions,
       ROUND(AVG(magnitude)::numeric, 3) AS avg_magnitude,
       MAX(magnitude) AS max_magnitude,
       ROUND(AVG(depth_km)::numeric, 3) AS avg_depth_km,
       COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_flag_count
FROM public.fact_earthquakes CROSS JOIN bounds;

-- 04. Kualitas dan konsistensi fitur (tahap 4 dan 5). Target semua kolom = 0.
-- Nilai negatif dikarantina berdasarkan kebijakan analisis proyek ini.
WITH f AS (
    SELECT *, event_time_utc AT TIME ZONE 'UTC' AS utc_time
    FROM public.fact_earthquakes
)
SELECT COUNT(*) FILTER (WHERE latitude NOT BETWEEN -90 AND 90
                        OR longitude NOT BETWEEN -180 AND 180) AS invalid_coordinates,
       COUNT(*) FILTER (WHERE magnitude < 0 OR depth_km < 0) AS negative_values,
       COUNT(*) FILTER (WHERE magnitude >= 'Infinity'::float8
                        OR depth_km >= 'Infinity'::float8) AS nonfinite_positive_or_nan,
       COUNT(*) FILTER (WHERE btrim(region) = '') AS blank_region,
       COUNT(*) FILTER (WHERE run_id IS NULL) AS missing_run_id,
       COUNT(*) FILTER (WHERE event_date <> utc_time::date
                        OR event_hour <> EXTRACT(HOUR FROM utc_time)
                        OR day_of_week <> to_char(utc_time, 'FMDay')) AS invalid_time_features,
       COUNT(*) FILTER (WHERE magnitude_category <>
           CASE WHEN magnitude < 4 THEN 'Minor' WHEN magnitude < 5 THEN 'Light'
                WHEN magnitude < 6 THEN 'Moderate' ELSE 'Strong' END) AS wrong_magnitude_category,
       COUNT(*) FILTER (WHERE depth_category <>
           CASE WHEN depth_km < 70 THEN 'Shallow' WHEN depth_km <= 300 THEN 'Intermediate'
                ELSE 'Deep' END) AS wrong_depth_category
FROM f;

-- 05. Periksa setiap kelompok pada lima summary, termasuk kelompok hilang/ekstra.
-- Rata-rata dibandingkan dengan toleransi absolut 0,00000001.
WITH expected AS (
    SELECT CASE WHEN GROUPING(magnitude_category) = 0 THEN 'summary_magnitude'
                WHEN GROUPING(depth_category) = 0 THEN 'summary_depth'
                WHEN GROUPING(event_hour) = 0 THEN 'summary_hourly'
                WHEN GROUPING(event_date) = 0 THEN 'summary_daily'
                ELSE 'summary_region' END AS table_name,
           COALESCE(magnitude_category, depth_category, region,
                    event_date::text || ':' || event_hour::text, event_date::text) AS group_key,
           COUNT(*) AS n, AVG(magnitude) AS avg_m, MAX(magnitude) AS max_m,
           AVG(depth_km) AS avg_d, COUNT(*) FILTER (WHERE tsunami = 1) AS flags
    FROM public.fact_earthquakes
    GROUP BY GROUPING SETS ((magnitude_category), (depth_category), (event_date),
                            (event_date, event_hour), (region))
), stored(table_name, group_key, n, avg_m, max_m, avg_d, flags) AS (
    SELECT 'summary_magnitude', magnitude_category, total_events, avg_magnitude,
           max_magnitude, avg_depth_km, tsunami_count FROM public.summary_magnitude
    UNION ALL
    SELECT 'summary_depth', depth_category, total_events, avg_magnitude,
           max_magnitude, avg_depth_km, tsunami_count FROM public.summary_depth
    UNION ALL
    SELECT 'summary_daily', event_date::text, total_events, avg_magnitude,
           max_magnitude, avg_depth_km, tsunami_count FROM public.summary_daily
    UNION ALL
    SELECT 'summary_hourly', event_date::text || ':' || event_hour::text,
           total_events, avg_magnitude, max_magnitude, avg_depth_km, tsunami_count
    FROM public.summary_hourly
    UNION ALL
    SELECT 'summary_region', region, total_events, avg_magnitude,
           max_magnitude, avg_depth_km, tsunami_count FROM public.summary_region
), checks AS (
    SELECT table_name, COUNT(e.n) AS expected_groups, COUNT(s.n) AS stored_groups,
           SUM(e.n) AS fact_events, SUM(s.n) AS summary_events,
           COUNT(*) FILTER (WHERE e.n IS DISTINCT FROM s.n
               OR e.flags IS DISTINCT FROM s.flags OR e.max_m IS DISTINCT FROM s.max_m
               OR s.avg_m IS NULL OR s.avg_d IS NULL
               OR abs(e.avg_m - s.avg_m) > 1e-8 OR abs(e.avg_d - s.avg_d) > 1e-8
           ) AS mismatched_groups
    FROM expected e FULL JOIN stored s USING (table_name, group_key)
    GROUP BY table_name
)
SELECT *, CASE WHEN mismatched_groups = 0 THEN 'PASS' ELSE 'REVIEW' END AS status
FROM checks ORDER BY table_name;

-- 06. Audit dan rekonsiliasi quarantine per run. Satu event dapat ditolak
-- pada beberapa run. Durasi run 365 hari pada proyek ini hanya permanent load.
WITH q AS (
    SELECT run_id, COUNT(*) AS quarantine_rows
    FROM public.quarantine_earthquakes GROUP BY run_id
)
SELECT a.run_id, a.window_start_utc AT TIME ZONE 'UTC' AS start_utc,
       a.window_end_utc AT TIME ZONE 'UTC' AS end_utc_exclusive,
       EXTRACT(EPOCH FROM (a.window_end_utc - a.window_start_utc))/86400 AS window_days,
       a.raw_count, a.clean_count, a.rejected_count, a.duplicate_count,
       COALESCE(q.quarantine_rows, 0) AS quarantine_rows,
       a.execution_duration_sec, a.status,
       a.started_at AT TIME ZONE 'UTC' AS started_utc,
       a.finished_at AT TIME ZONE 'UTC' AS finished_utc,
       CASE WHEN a.status = 'SUCCESS' AND a.finished_at >= a.started_at
                 AND a.raw_count = a.clean_count + a.rejected_count + a.duplicate_count
                 AND a.rejected_count = COALESCE(q.quarantine_rows, 0)
            THEN 'PASS' ELSE 'REVIEW' END AS reconciliation
FROM public.pipeline_run_audit a LEFT JOIN q USING (run_id)
ORDER BY a.started_at;

-- 07. Pelanggaran per aturan pada run tahunan terakhir yang berhasil.
-- Satu record dapat melanggar dua aturan. Persentase dihitung dari raw_count.
-- Acuan 9.10.4.1: 5.873 + 2.076 + 17 = 7.966 pelanggaran pada 7.176 record.
WITH annual AS (
    SELECT run_id, raw_count, rejected_count
    FROM public.pipeline_run_audit
    WHERE status = 'SUCCESS'
      AND window_start_utc = TIMESTAMPTZ '2025-12-13 00:00:00+00'
      AND window_end_utc = TIMESTAMPTZ '2026-12-13 00:00:00+00'
    ORDER BY finished_at DESC NULLS LAST LIMIT 1
)
SELECT a.run_id, btrim(r.reason) AS reason, COUNT(*) AS violations,
       ROUND(100.0 * COUNT(*) / NULLIF(a.raw_count, 0), 4) AS pct_raw,
       a.rejected_count AS rejected_records_in_run
FROM annual a JOIN public.quarantine_earthquakes q USING (run_id)
CROSS JOIN LATERAL unnest(string_to_array(q.rejection_reason, '|')) AS r(reason)
GROUP BY a.run_id, a.raw_count, a.rejected_count, btrim(r.reason)
ORDER BY violations DESC;

-- 08. Sampel untuk memeriksa hasil load.
SELECT event_id, event_time_utc AT TIME ZONE 'UTC' AS time_utc, magnitude,
       magnitude_category, depth_km, depth_category, region, tsunami, significance
FROM public.fact_earthquakes
ORDER BY event_time_utc DESC, event_id LIMIT 20;

-- 09. Ukuran database aktif dan tabel proyek dalam MiB.
SELECT relname AS table_name,
       ROUND(pg_database_size(current_database()) / 1048576.0, 3) AS database_mib,
       ROUND(pg_relation_size(relid) / 1048576.0, 4) AS data_mib,
       ROUND(pg_indexes_size(relid) / 1048576.0, 4) AS indexes_mib,
       ROUND(pg_total_relation_size(relid) / 1048576.0, 4) AS total_table_mib
FROM pg_catalog.pg_statio_user_tables
WHERE schemaname = 'public' AND relname IN (
    'fact_earthquakes','pipeline_run_audit','quarantine_earthquakes',
    'summary_magnitude','summary_depth','summary_daily','summary_hourly','summary_region'
)
ORDER BY pg_total_relation_size(relid) DESC;

-- 10. Daftar indeks, termasuk indeks otomatis untuk primary key.
SELECT tablename, indexname, indexdef
FROM pg_catalog.pg_indexes
WHERE schemaname = 'public' AND tablename IN (
    'fact_earthquakes','pipeline_run_audit','quarantine_earthquakes',
    'summary_magnitude','summary_depth','summary_daily','summary_hourly','summary_region'
)
ORDER BY tablename, indexname;
