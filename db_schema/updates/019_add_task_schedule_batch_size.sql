ALTER TABLE public.task_schedule
    ADD COLUMN IF NOT EXISTS batch_size integer;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_task_schedule_batch_size_positive'
    ) THEN
        ALTER TABLE public.task_schedule
            ADD CONSTRAINT ck_task_schedule_batch_size_positive
            CHECK (batch_size IS NULL OR batch_size > 0);
    END IF;
END $$;
