BEGIN;

-- 1. Satu baris per eksekusi. Python membuat UUID sebelum proses load.
-- Rentang UTC menggunakan [window_start_utc, window_end_utc).
CREATE TABLE IF NOT EXISTS public.pipeline_run_audit (
    run_id UUID PRIMARY KEY,
    window_start_utc TIMESTAMPTZ NOT NULL,
    window_end_utc TIMESTAMPTZ NOT NULL,
    raw_count INTEGER DEFAULT 0,
    clean_count INTEGER DEFAULT 0,
    rejected_count INTEGER DEFAULT 0,
    duplicate_count INTEGER DEFAULT 0,
    execution_duration_sec DOUBLE PRECISION,
    status VARCHAR(20) NOT NULL,
    error_message TEXT,
    started_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMPTZ,
    CHECK (window_end_utc > window_start_utc),
    CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED'))
);

-- 2. Satu baris per event USGS. ON CONFLICT (event_id) pada notebook
-- memperbarui versi event dan updated_at, serta mempertahankan created_at.
CREATE TABLE IF NOT EXISTS public.fact_earthquakes (
    event_id TEXT PRIMARY KEY,
    event_time_utc TIMESTAMPTZ NOT NULL,
    magnitude DOUBLE PRECISION NOT NULL,
    depth_km DOUBLE PRECISION NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    place TEXT,
    region TEXT NOT NULL,
    magnitude_category VARCHAR(20) NOT NULL,
    depth_category VARCHAR(20) NOT NULL,
    event_date DATE NOT NULL,
    event_hour SMALLINT NOT NULL,
    day_of_week VARCHAR(15) NOT NULL,
    tsunami SMALLINT,
    alert VARCHAR(20),
    significance INTEGER,
    event_type TEXT,
    source_updated_at TIMESTAMPTZ,
    event_url TEXT,
    run_id UUID REFERENCES public.pipeline_run_audit(run_id),
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CHECK (latitude BETWEEN -90 AND 90),
    CHECK (longitude BETWEEN -180 AND 180),
    CHECK (event_hour BETWEEN 0 AND 23),
    CHECK (tsunami IN (0, 1)),
    CHECK (magnitude_category IN ('Minor', 'Light', 'Moderate', 'Strong')),
    CHECK (depth_category IN ('Shallow', 'Intermediate', 'Deep'))
);

-- 3. Satu baris per record yang ditolak pada setiap run.
-- ID sumber boleh kosong. Beberapa alasan dipisahkan dengan karakter |.
CREATE TABLE IF NOT EXISTS public.quarantine_earthquakes (
    quarantine_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES public.pipeline_run_audit(run_id),
    event_id TEXT,
    raw_data JSONB NOT NULL,
    rejection_reason TEXT NOT NULL,
    rejected_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 4–8. Notebook menghitung ulang lima ringkasan global setelah UPSERT.
-- tsunami_count menghitung event dengan flag tsunami = 1.
CREATE TABLE IF NOT EXISTS public.summary_magnitude (
    magnitude_category VARCHAR(20) PRIMARY KEY,
    total_events BIGINT NOT NULL,
    avg_magnitude DOUBLE PRECISION,
    max_magnitude DOUBLE PRECISION,
    avg_depth_km DOUBLE PRECISION,
    tsunami_count BIGINT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.summary_depth (
    depth_category VARCHAR(20) PRIMARY KEY,
    total_events BIGINT NOT NULL,
    avg_depth_km DOUBLE PRECISION,
    avg_magnitude DOUBLE PRECISION,
    max_magnitude DOUBLE PRECISION,
    tsunami_count BIGINT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.summary_daily (
    event_date DATE PRIMARY KEY,
    total_events BIGINT NOT NULL,
    avg_magnitude DOUBLE PRECISION,
    max_magnitude DOUBLE PRECISION,
    avg_depth_km DOUBLE PRECISION,
    tsunami_count BIGINT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.summary_hourly (
    event_date DATE NOT NULL,
    event_hour SMALLINT NOT NULL,
    total_events BIGINT NOT NULL,
    avg_magnitude DOUBLE PRECISION,
    max_magnitude DOUBLE PRECISION,
    avg_depth_km DOUBLE PRECISION,
    tsunami_count BIGINT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (event_date, event_hour),
    CHECK (event_hour BETWEEN 0 AND 23)
);

CREATE TABLE IF NOT EXISTS public.summary_region (
    region TEXT PRIMARY KEY,
    total_events BIGINT NOT NULL,
    avg_magnitude DOUBLE PRECISION,
    max_magnitude DOUBLE PRECISION,
    avg_depth_km DOUBLE PRECISION,
    tsunami_count BIGINT,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Sembilan indeks tambahan di luar indeks primary key.
CREATE INDEX IF NOT EXISTS idx_event_time ON public.fact_earthquakes (event_time_utc);
CREATE INDEX IF NOT EXISTS idx_event_date ON public.fact_earthquakes (event_date);
CREATE INDEX IF NOT EXISTS idx_region ON public.fact_earthquakes (region);
CREATE INDEX IF NOT EXISTS idx_magnitude ON public.fact_earthquakes (magnitude);
CREATE INDEX IF NOT EXISTS idx_depth ON public.fact_earthquakes (depth_km);
CREATE INDEX IF NOT EXISTS idx_region_time ON public.fact_earthquakes (region, event_time_utc);
CREATE INDEX IF NOT EXISTS idx_fact_run_id ON public.fact_earthquakes (run_id);
CREATE INDEX IF NOT EXISTS idx_quarantine_run_id ON public.quarantine_earthquakes (run_id);
CREATE INDEX IF NOT EXISTS idx_audit_started_at ON public.pipeline_run_audit (started_at DESC);

COMMIT;
