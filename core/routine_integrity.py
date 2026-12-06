"""
Targeted, idempotent repairs for verified routine corrections.

Normal page/API reads use this module instead of destructive full-table
reseeding. Each repair is scoped to exact day/room/time/teacher identities.
"""


def _ensure_mapping(sb, code, full_name, kind):
    current = (
        sb.table("mappings")
        .select("code,full_name,type")
        .eq("code", code)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not current or current[0].get("full_name") != full_name or current[0].get("type") != kind:
        sb.table("mappings").upsert(
            {"code": code, "full_name": full_name, "type": kind},
            on_conflict="code",
        ).execute()


def repair_sunday_pkp_statistics(sb):
    """
    Correct the Sunday PKP Statistics-I row and restore the missing Wednesday
    class confirmed in the supplied workbook.

    Sunday:
      Sunday / Room 201 / 09:00-10:10 / PKP / GED-2102
      BBA / Year 2 / Semester 1 / 2024-25

    Wednesday:
      Wednesday / Room 1001 / 09:00-10:10 / HR / MGT-4203
      BBA / Year 4 / Semester 2 / 2021-22

    Safe to call repeatedly. It never deletes routine rows.
    """
    _ensure_mapping(sb, "GED-2102", "Statistics-I", "course")
    _ensure_mapping(sb, "MGT-4203", "Innovation and Change Management", "course")
    _ensure_mapping(sb, "HR", "Habibur Rahaman", "teacher")

    # --- Correct the exact Sunday PKP course code and batch metadata. ---
    wrong_rows = (
        sb.table("routines")
        .select("id,course_code,program,course_year,course_semester,session")
        .eq("day", "Sunday")
        .eq("room_no", "201")
        .eq("time_start", "09:00")
        .eq("time_end", "10:10")
        .eq("teacher_code", "PKP")
        .eq("course_code", "MGT-2102")
        .limit(2)
        .execute()
        .data
        or []
    )
    correct_rows = (
        sb.table("routines")
        .select("id,course_code,program,course_year,course_semester,session")
        .eq("day", "Sunday")
        .eq("room_no", "201")
        .eq("time_start", "09:00")
        .eq("time_end", "10:10")
        .eq("teacher_code", "PKP")
        .eq("course_code", "GED-2102")
        .limit(2)
        .execute()
        .data
        or []
    )

    if len(wrong_rows) > 1 or len(correct_rows) > 1:
        raise RuntimeError("Sunday Room 201 09:00-10:10 PKP routine slot is duplicated; manual review is required.")
    if wrong_rows and correct_rows:
        raise RuntimeError("Both MGT-2102 and GED-2102 exist in the same Sunday PKP slot; refusing to keep a duplicate.")

    pkp_target = wrong_rows[0] if wrong_rows else (correct_rows[0] if correct_rows else None)
    if not pkp_target:
        raise RuntimeError("Sunday Room 201 09:00-10:10 PKP routine slot was not found; refusing to guess or create a replacement.")
    pkp_updated = False
    if pkp_target:
        expected = {
            "course_code": "GED-2102",
            "program": "BBA",
            "course_year": 2,
            "course_semester": 1,
            "session": "2024-25",
        }
        actual = {key: pkp_target.get(key) for key in expected}
        if actual != expected:
            sb.table("routines").update(expected).eq("id", pkp_target["id"]).execute()
            pkp_updated = True

    # --- Restore Wednesday Room 1001 class documented in the workbook. ---
    wed_slot = (
        sb.table("routines")
        .select("id,course_code,teacher_code,program,course_year,course_semester,session")
        .eq("day", "Wednesday")
        .eq("room_no", "1001")
        .eq("time_start", "09:00")
        .eq("time_end", "10:10")
        .limit(2)
        .execute()
        .data
        or []
    )
    if len(wed_slot) > 1:
        raise RuntimeError("Wednesday Room 1001 09:00-10:10 contains duplicate routine rows; manual review is required.")

    wed_payload = {
        "day": "Wednesday",
        "room_no": "1001",
        "time_slot": "9.00-10.10",
        "time_start": "09:00",
        "time_end": "10:10",
        "course_code": "MGT-4203",
        "teacher_code": "HR",
        "program": "BBA",
        "course_year": 4,
        "course_semester": 2,
        "session": "2021-22",
        "effective_from": "2026-11-22",
    }
    wed_added = False
    if wed_slot:
        existing = wed_slot[0]
        if existing.get("course_code") != "MGT-4203" or existing.get("teacher_code") != "HR":
            raise RuntimeError("Wednesday Room 1001 09:00-10:10 is occupied by a different class; refusing to overwrite it.")
        expected_wed = {
            "program": "BBA",
            "course_year": 4,
            "course_semester": 2,
            "session": "2021-22",
        }
        actual_wed = {key: existing.get(key) for key in expected_wed}
        if actual_wed != expected_wed:
            sb.table("routines").update(expected_wed).eq("id", existing["id"]).execute()
    else:
        room_conflict = (
            sb.table("routines")
            .select("id")
            .eq("day", "Wednesday")
            .eq("room_no", "1001")
            .lt("time_start", "10:10")
            .gt("time_end", "09:00")
            .limit(1)
            .execute()
            .data
            or []
        )
        teacher_conflict = (
            sb.table("routines")
            .select("id")
            .eq("day", "Wednesday")
            .eq("teacher_code", "HR")
            .lt("time_start", "10:10")
            .gt("time_end", "09:00")
            .limit(1)
            .execute()
            .data
            or []
        )
        if room_conflict or teacher_conflict:
            raise RuntimeError("Cannot restore Wednesday MGT-4203: room or teacher conflict exists.")

        # Stable UUID makes concurrent/repeated calls idempotent.
        wed_payload["id"] = "3d9f0d3e-6a4f-4fa6-87e5-6b2d2f9a1f01"
        existing_id = (
            sb.table("routines")
            .select("id,day,room_no,time_start,time_end,course_code,teacher_code")
            .eq("id", wed_payload["id"])
            .limit(1)
            .execute()
            .data
            or []
        )
        if existing_id:
            row = existing_id[0]
            if (
                row.get("day") != "Wednesday"
                or row.get("room_no") != "1001"
                or row.get("time_start") != "09:00"
                or row.get("time_end") != "10:10"
                or row.get("course_code") != "MGT-4203"
                or row.get("teacher_code") != "HR"
            ):
                raise RuntimeError("Stable repair ID is already used by a different routine row.")
        sb.table("routines").upsert(wed_payload, on_conflict="id").execute()
        wed_added = True

    # Verify the restored Wednesday row exists exactly once.
    wed_verify = (
        sb.table("routines")
        .select("id")
        .eq("day", "Wednesday")
        .eq("room_no", "1001")
        .eq("time_start", "09:00")
        .eq("time_end", "10:10")
        .eq("course_code", "MGT-4203")
        .eq("teacher_code", "HR")
        .eq("program", "BBA")
        .eq("course_year", 4)
        .eq("course_semester", 2)
        .eq("session", "2021-22")
        .limit(2)
        .execute()
        .data
        or []
    )
    if len(wed_verify) != 1:
        raise RuntimeError("Wednesday MGT-4203 repair verification failed.")

    # Remove the old placeholder mapping only when no routine still references it.
    remaining_old_rows = (
        sb.table("routines")
        .select("id")
        .eq("course_code", "MGT-2102")
        .limit(1)
        .execute()
        .data
        or []
    )
    removed_legacy_mapping = False
    if not remaining_old_rows:
        legacy = (
            sb.table("mappings")
            .select("code,full_name,type")
            .eq("code", "MGT-2102")
            .limit(1)
            .execute()
            .data
            or []
        )
        if legacy and legacy[0].get("type") == "course" and legacy[0].get("full_name") == "MGT-2102":
            sb.table("mappings").delete().eq("code", "MGT-2102").eq("type", "course").execute()
            removed_legacy_mapping = True

    return {
        "sunday_pkp_course_code": "GED-2102",
        "sunday_pkp_course_name": "Statistics-I",
        "sunday_pkp_batch": "BBA / Year 2 / Semester 1 / 2024-25",
        "sunday_pkp_updated": pkp_updated or bool(wrong_rows),
        "wednesday_missing_class_added": wed_added,
        "wednesday_course_code": "MGT-4203",
        "wednesday_teacher_code": "HR",
        "wednesday_batch": "BBA / Year 4 / Semester 2 / 2021-22",
        "removed_legacy_mgt_2102_mapping": removed_legacy_mapping,
    }
