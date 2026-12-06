-- Safe, targeted correction of the 22 Nov 2026 canonical routine.
-- 1) Sunday PKP: MGT-2102 -> GED-2102 (Statistics-I)
-- 2) Restore the workbook class omitted by the old 55-row code seed:
--    Wednesday / Room 1001 / 09:00-10:10 / HR / MGT-4203
-- This migration never truncates or replaces the routines table.
-- It is safe to run more than once.

begin;

insert into public.mappings (code, full_name, type)
values
    ('GED-2102', 'Statistics-I', 'course'),
    ('MGT-4203', 'Innovation and Change Management', 'course'),
    ('HR', 'Habibur Rahaman', 'teacher')
on conflict (code) do update
set full_name = excluded.full_name,
    type = excluded.type;

do $$
declare
    v_wrong_count integer;
    v_correct_count integer;
    v_wed_count integer;
    v_room_conflict integer;
    v_teacher_conflict integer;
    v_final_pkp_count integer;
    v_final_wed_count integer;
    v_remaining_legacy_count integer;
begin
    -- Correct the exact Sunday PKP entry without changing its teacher or time.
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
        raise exception 'Routine correction stopped: both old and corrected Sunday PKP rows exist.';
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
        raise exception 'Routine correction stopped: Sunday Room 201 09:00-10:10 PKP row was not found.';
    end if;

    -- Restore the missing class shown in both Routine and Official_View sheets.
    select count(*) into v_wed_count
    from public.routines
    where day = 'Wednesday'
      and room_no = '1001'
      and time_start = '09:00'
      and time_end = '10:10';

    if v_wed_count > 1 then
        raise exception 'Routine correction stopped: Wednesday Room 1001 09:00-10:10 has duplicate rows.';
    elsif v_wed_count = 0 then
        select count(*) into v_room_conflict
        from public.routines
        where day = 'Wednesday'
          and room_no = '1001'
          and time_start < '10:10'
          and time_end > '09:00';

        select count(*) into v_teacher_conflict
        from public.routines
        where day = 'Wednesday'
          and teacher_code = 'HR'
          and time_start < '10:10'
          and time_end > '09:00';

        if v_room_conflict > 0 or v_teacher_conflict > 0 then
            raise exception 'Cannot restore Wednesday MGT-4203: room or teacher conflict exists.';
        end if;

        insert into public.routines (
            id, day, room_no, time_slot, time_start, time_end,
            course_code, teacher_code, program, course_year,
            course_semester, session, effective_from
        )
        values (
            '3d9f0d3e-6a4f-4fa6-87e5-6b2d2f9a1f01'::uuid,
            'Wednesday', '1001', '9.00-10.10', '09:00', '10:10',
            'MGT-4203', 'HR', 'BBA', 4, 2, '2021-22', DATE '2026-11-22'
        )
        on conflict (id) do nothing;
    else
        if not exists (
            select 1 from public.routines
            where day = 'Wednesday'
              and room_no = '1001'
              and time_start = '09:00'
              and time_end = '10:10'
              and teacher_code = 'HR'
              and course_code = 'MGT-4203'
        ) then
            raise exception 'Wednesday Room 1001 09:00-10:10 is occupied by a different class.';
        end if;

        update public.routines
        set program = 'BBA',
            course_year = 4,
            course_semester = 2,
            session = '2021-22'
        where day = 'Wednesday'
          and room_no = '1001'
          and time_start = '09:00'
          and time_end = '10:10'
          and teacher_code = 'HR'
          and course_code = 'MGT-4203';
    end if;

    select count(*) into v_final_pkp_count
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

    select count(*) into v_final_wed_count
    from public.routines
    where day = 'Wednesday'
      and room_no = '1001'
      and time_start = '09:00'
      and time_end = '10:10'
      and teacher_code = 'HR'
      and course_code = 'MGT-4203'
      and program = 'BBA'
      and course_year = 4
      and course_semester = 2
      and session = '2021-22';

    if v_final_pkp_count <> 1 or v_final_wed_count <> 1 then
        raise exception 'Routine correction verification failed (Sunday PKP: %, Wednesday HR: %).',
            v_final_pkp_count, v_final_wed_count;
    end if;

    -- Remove the old placeholder mapping only when no routine references it.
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
