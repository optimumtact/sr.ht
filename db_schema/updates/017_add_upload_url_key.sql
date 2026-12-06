ALTER TABLE public.upload
    ADD COLUMN IF NOT EXISTS url_key character varying;

UPDATE public.upload
SET url_key = hash
WHERE url_key IS NULL;

ALTER TABLE public.upload
    ALTER COLUMN url_key SET NOT NULL;
