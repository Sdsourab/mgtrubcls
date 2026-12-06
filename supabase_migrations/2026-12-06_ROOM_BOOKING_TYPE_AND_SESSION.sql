-- Faculty Room Booking: allow room_booking records and persist session metadata.
-- Safe for existing data: preserves current and application-supported types.

BEGIN;

ALTER TABLE public.class_changes
  ADD COLUMN IF NOT EXISTS session text;

DO $$
DECLARE
  allowed_types text[] := ARRAY['cancel', 'extra', 'room_booking']::text[];
  existing_type text;
BEGIN
  -- Preserve any additional legacy type values already in this table.
  FOR existing_type IN
    SELECT DISTINCT type
    FROM public.class_changes
    WHERE type IS NOT NULL
  LOOP
    IF NOT (existing_type = ANY(allowed_types)) THEN
      allowed_types := array_append(allowed_types, existing_type);
    END IF;
  END LOOP;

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
