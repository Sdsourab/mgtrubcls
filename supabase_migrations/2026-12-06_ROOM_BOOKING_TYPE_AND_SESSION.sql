-- Faculty Room Booking: allow room_booking records and persist session metadata.
-- Safe for existing data: preserves current class_changes.type values and adds room_booking.

BEGIN;

ALTER TABLE public.class_changes
  ADD COLUMN IF NOT EXISTS session text;

DO $$
DECLARE
  allowed_types text[];
BEGIN
  SELECT COALESCE(array_agg(DISTINCT type), ARRAY['cancel','extra']::text[])
    INTO allowed_types
  FROM public.class_changes
  WHERE type IS NOT NULL;

  IF NOT ('room_booking' = ANY(allowed_types)) THEN
    allowed_types := array_append(allowed_types, 'room_booking');
  END IF;

  ALTER TABLE public.class_changes
    DROP CONSTRAINT IF EXISTS class_changes_type_check;

  EXECUTE format(
    'ALTER TABLE public.class_changes ADD CONSTRAINT class_changes_type_check CHECK (type = ANY (%L::text[])) NOT VALID',
    allowed_types
  );
END $$;

CREATE INDEX IF NOT EXISTS idx_class_changes_room_booking_date_room
  ON public.class_changes(change_date, room_no)
  WHERE type = 'room_booking';

CREATE INDEX IF NOT EXISTS idx_class_changes_room_booking_creator
  ON public.class_changes(created_by, change_date)
  WHERE type = 'room_booking';

COMMIT;
