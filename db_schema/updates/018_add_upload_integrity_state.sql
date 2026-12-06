ALTER TABLE public.upload
    ADD COLUMN IF NOT EXISTS integrity_state character varying(16);

ALTER TABLE public.upload
    ADD COLUMN IF NOT EXISTS integrity_detail text;

ALTER TABLE public.upload
    ADD COLUMN IF NOT EXISTS validated_at timestamp without time zone;

ALTER TABLE public.upload
    ADD COLUMN IF NOT EXISTS validate_next timestamp without time zone;

UPDATE public.upload
SET integrity_state = 'ok'
WHERE integrity_state IS NULL;

ALTER TABLE public.upload
    ALTER COLUMN integrity_state SET NOT NULL;

ALTER TABLE public.upload
    ALTER COLUMN integrity_state SET DEFAULT 'ok';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_upload_integrity_state'
    ) THEN
        ALTER TABLE public.upload
            ADD CONSTRAINT ck_upload_integrity_state
            CHECK (integrity_state IN ('ok', 'missing', 'mismatch', 'error'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_upload_validate_next
    ON public.upload (validate_next);

CREATE INDEX IF NOT EXISTS ix_upload_integrity_state
    ON public.upload (integrity_state);
