ALTER TABLE public.storage_inventory
    ADD COLUMN IF NOT EXISTS thumbnail boolean NOT NULL DEFAULT FALSE;

ALTER TABLE public.storage_inventory_staging
    ADD COLUMN IF NOT EXISTS thumbnail boolean NOT NULL DEFAULT FALSE;
