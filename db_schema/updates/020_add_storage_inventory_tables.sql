CREATE TABLE IF NOT EXISTS public.storage_inventory (
    path character varying NOT NULL,
    size_bytes bigint,
    modified_at timestamp without time zone,
    scanned_at timestamp without time zone NOT NULL,
    CONSTRAINT storage_inventory_pkey PRIMARY KEY (path)
);

CREATE TABLE IF NOT EXISTS public.storage_inventory_staging (
    path character varying NOT NULL,
    size_bytes bigint,
    modified_at timestamp without time zone,
    scanned_at timestamp without time zone NOT NULL,
    CONSTRAINT storage_inventory_staging_pkey PRIMARY KEY (path)
);

CREATE TABLE IF NOT EXISTS public.storage_inventory_scan (
    id integer NOT NULL,
    status character varying(16) NOT NULL DEFAULT 'running',
    started_at timestamp without time zone NOT NULL,
    completed_at timestamp without time zone,
    files_seen integer NOT NULL DEFAULT 0,
    staging_count integer NOT NULL DEFAULT 0,
    error_detail text,
    CONSTRAINT storage_inventory_scan_pkey PRIMARY KEY (id),
    CONSTRAINT ck_storage_inventory_scan_status
        CHECK (status IN ('running', 'complete', 'failed'))
);

CREATE SEQUENCE IF NOT EXISTS public.storage_inventory_scan_id_seq;
ALTER TABLE public.storage_inventory_scan
    ALTER COLUMN id SET DEFAULT nextval('public.storage_inventory_scan_id_seq');
ALTER SEQUENCE public.storage_inventory_scan_id_seq OWNED BY public.storage_inventory_scan.id;

CREATE INDEX IF NOT EXISTS ix_storage_inventory_scanned_at
    ON public.storage_inventory (scanned_at);
CREATE INDEX IF NOT EXISTS ix_storage_inventory_staging_scanned_at
    ON public.storage_inventory_staging (scanned_at);
CREATE INDEX IF NOT EXISTS ix_upload_path
    ON public.upload (path);
