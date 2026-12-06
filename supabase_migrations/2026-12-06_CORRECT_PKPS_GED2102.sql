-- Safe, targeted correction for the Sunday PKP Statistics-I class.
-- Does not reseed, truncate, or replace the routines table.
-- Safe to run more than once.

begin;

-- Ensure the correct course mapping exists before the routine code is changed.
insert into public.mappings (code, full_name, type)
values ('GED-2102', 'Statistics-I', 'course')
on conflict (code) do update
set full_name = excluded.full_name,
    type = excluded.type;

do $$
declare
    v_wrong_count integer;
    v_correct_count integer;
    v_final_count integer;
    v_remaining_legacy_count integer;
begin
    select count(*) into v_wrong_count
    from public.routines
    where day = 'Sunday'
      and room_no = '201'
      and time_start = '09:00'
      and time_end = '10:10'
      and teacher_code = 'PKP'
      and course_code = 'MGT-2102';

    select count(*) into v_correct_count
    from public.routines
    where day = 'Sunday'
      and room_no = '201'
      and time_start = '09:00'
      and time_end = '10:10'
      and teacher_code = 'PKP'
      and course_code = 'GED-2102';

    if v_wrong_count > 1 or v_correct_count > 1 then
        raise exception 'Routine correction stopped: duplicate Sunday PKP slot found.';
    end if;

    if v_wrong_count = 1 and v_correct_count = 1 then
        raise exception 'Routine correction stopped: both old and corrected course rows exist.';
    elsif v_wrong_count = 1 then
        update public.routines
        set course_code = 'GED-2102',
            program = 'BBA',
            course_year = 2,
            course_semester = 1,
            session = '2024-25'
        where day = 'Sunday'
          and room_no = '201'
          and time_start = '09:00'
          and time_end = '10:10'
          and teacher_code = 'PKP'
          and course_code = 'MGT-2102';
    elsif v_correct_count = 1 then
        -- Idempotent re-run: keep the same row and ensure its batch metadata.
        update public.routines
        set program = 'BBA',
            course_year = 2,
            course_semester = 1,
            session = '2024-25'
        where day = 'Sunday'
          and room_no = '201'
          and time_start = '09:00'
          and time_end = '10:10'
          and teacher_code = 'PKP'
          and course_code = 'GED-2102';
    else
        raise exception 'Routine correction stopped: expected Sunday Room 201 09:00–10:10 PKP row was not found.';
    end if;

    select count(*) into v_final_count
    from public.routines
    where day = 'Sunday'
      and room_no = '201'
      and time_start = '09:00'
      and time_end = '10:10'
      and teacher_code = 'PKP'
      and course_code = 'GED-2102'
      and program = 'BBA'
      and course_year = 2
      and course_semester = 1
      and session = '2024-25';

    if v_final_count <> 1 then
        raise exception 'Routine correction verification failed: expected one corrected row, found %.', v_final_count;
    end if;

    -- Remove the old placeholder mapping only when no routine still uses it.
    select count(*) into v_remaining_legacy_count
    from public.routines
    where course_code = 'MGT-2102';

    if v_remaining_legacy_count = 0 then
        delete from public.mappings
        where code = 'MGT-2102'
          and type = 'course'
          and full_name = 'MGT-2102';
    end if;
end;
$$;

commit;
