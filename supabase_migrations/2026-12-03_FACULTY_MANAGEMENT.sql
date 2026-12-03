-- UniSync Faculty Management Center
-- Run once in Supabase SQL Editor.

-- 1) CR is already used by the application; make the database constraint match the app.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conrelid = 'public.profiles'::regclass
      AND conname = 'profiles_role_check'
  ) THEN
    ALTER TABLE public.profiles DROP CONSTRAINT profiles_role_check;
  END IF;
EXCEPTION WHEN undefined_table THEN
  NULL;
END $$;

ALTER TABLE public.profiles
  ADD CONSTRAINT profiles_role_check
  CHECK (role IN ('admin','teacher','cr','student'));

-- 2) Persistent room booking records.
CREATE TABLE IF NOT EXISTS public.room_bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_date DATE NOT NULL,
  room_no TEXT NOT NULL,
  time_start TEXT NOT NULL,
  time_end TEXT NOT NULL,
  purpose TEXT NOT NULL,
  course_code TEXT,
  program TEXT,
  target_year INT,
  target_semester INT,
  session TEXT,
  created_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  created_by_name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active','cancelled')),
  created_at TIMESTAMPTZ DEFAULT now(),
  cancelled_at TIMESTAMPTZ
);

ALTER TABLE public.room_bookings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Service role manages room_bookings" ON public.room_bookings;
CREATE POLICY "Service role manages room_bookings"
  ON public.room_bookings FOR ALL
  USING (true);

CREATE INDEX IF NOT EXISTS idx_room_bookings_date_room
  ON public.room_bookings(booking_date, room_no);

CREATE INDEX IF NOT EXISTS idx_room_bookings_status
  ON public.room_bookings(status);

CREATE INDEX IF NOT EXISTS idx_room_bookings_creator
  ON public.room_bookings(created_by);

-- 3) Helpful routine query indexes.
CREATE INDEX IF NOT EXISTS idx_routines_batch_day_slot
  ON public.routines(program, course_year, course_semester, session, day, time_start);



-- 4) Exact class-change targeting: one cancellation/extra record belongs to one routine slot.
ALTER TABLE public.class_changes
  ADD COLUMN IF NOT EXISTS routine_id uuid REFERENCES public.routines(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_class_changes_routine_date
  ON public.class_changes(routine_id, change_date);


-- 5) Database-level routine conflict guard.
CREATE OR REPLACE FUNCTION public.fn_unisync_validate_routine_conflict()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM public.routines r
    WHERE r.id <> NEW.id
      AND r.day = NEW.day
      AND r.time_start < NEW.time_end
      AND r.time_end > NEW.time_start
      AND (
        r.room_no = NEW.room_no
        OR (
          r.program = NEW.program
          AND r.course_year = NEW.course_year
          AND r.course_semester = NEW.course_semester
        )
        OR (
          r.teacher_code IS NOT NULL
          AND NEW.teacher_code IS NOT NULL
          AND r.teacher_code = NEW.teacher_code
        )
      )
  ) THEN
    RAISE EXCEPTION 'Routine conflict: room, batch, or teacher already has an overlapping class';
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_unisync_routine_conflict ON public.routines;
CREATE TRIGGER trg_unisync_routine_conflict
BEFORE INSERT OR UPDATE ON public.routines
FOR EACH ROW
EXECUTE FUNCTION public.fn_unisync_validate_routine_conflict();
