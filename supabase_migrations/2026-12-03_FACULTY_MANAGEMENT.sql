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
