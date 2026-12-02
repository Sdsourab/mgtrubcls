-- UniSync — routine migration for the final 22 November 2026 timetable
-- Run once in Supabase SQL Editor before using Admin → Routine → Reseed.
-- This migration is idempotent.

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS program text DEFAULT 'ALL';

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_year int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_semester int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS effective_from date;

UPDATE public.routines
SET
    program = CASE
        WHEN course_code LIKE 'HRM-%' THEN 'MBA'
        WHEN course_code IS NOT NULL THEN 'BBA'
        ELSE COALESCE(program, 'ALL')
    END,
    course_year = CASE
        WHEN course_code IN ('MGT-1101','MGT-1102','MGT-1103','MGT-1104','MGT-1105','GED-1202') THEN 1
        WHEN course_code IN ('MGT-2101','MGT-2102','GED-2102','GED-2103','GED-2104','MGT-2105') THEN 2
        WHEN course_code LIKE 'MGT-31%' THEN 3
        WHEN course_code LIKE 'MGT-41%' THEN 4
        WHEN course_code LIKE 'MGT-42%' THEN 4
        WHEN course_code = 'HRM-5102' THEN 1
        WHEN course_code LIKE 'HRM-52%' THEN 2
        ELSE course_year
    END,
    course_semester = CASE
        WHEN course_code IN ('MGT-1101','MGT-1102','MGT-1103','MGT-1104','MGT-1105','GED-1202') THEN 2
        WHEN course_code IN ('MGT-2101','MGT-2102','GED-2102','GED-2103','GED-2104','MGT-2105') THEN 1
        WHEN course_code LIKE 'MGT-31%' THEN 1
        WHEN course_code LIKE 'MGT-41%' THEN 1
        WHEN course_code LIKE 'MGT-42%' THEN 2
        WHEN course_code = 'HRM-5102' THEN 1
        WHEN course_code LIKE 'HRM-52%' THEN 2
        ELSE course_semester
    END
WHERE course_year IS NULL OR course_semester IS NULL;

CREATE INDEX IF NOT EXISTS idx_routines_batch
    ON public.routines(program, course_year, course_semester);

-- After this migration:
-- 1. Open UniSync Admin → Routine Management.
-- 2. Run the 22 November 2026 official seed/reseed action.
-- 3. Confirm the routine count is 55.
