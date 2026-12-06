"""
Targeted, idempotent repairs for verified routine corrections.

Normal page/API reads use this module instead of destructive full-table
reseeding. Each repair is scoped to an exact day/room/time/teacher slot.
"""

def repair_sunday_pkp_statistics(sb):
    """
    1) Correct Sunday Room 201, 09:00-10:10, PKP:
       MGT-2102 -> GED-2102 (Statistics-I)
       BBA / Year 2 / Semester 1 / Session 2024-25

    2) Restore the source-workbook class omitted from the old 55-row seed:
       Wednesday Room 1001, 09:00-10:10, HR, MGT-4203
       BBA / Year 4 / Semester 2 / Session 2021-22

    Safe to call repeatedly. No routine rows are deleted.
    """
    # Ensure the corrected course mapping exists before changing the row.
    course_mapping = (
        sb.table("mappings")
        .select("code,full_name,type")
        .eq("code", "GED-2102")
        .limit(1)
        .execute()
        .data
        or []
    )
    if not course_mapping or course_mapping[0].get("full_name") != "Statistics-I" or course_mapping[0].get("type") != "course":
        sb.table("mappings").upsert(
            {"code": "GED-2102", "full_name": "Statistics-I", "type": "course"},
            on_conflict="code",
        ).execute()

    # --- Repair the Sunday PKP course code and its batch metadata. ---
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

    # --- Restore the missing Wednesday Room 1001 class from the workbook. ---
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
            .eq("time_start", "09:00")
            .eq("time_end", "10:10")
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
            .eq("time_start", "09:00")
            .eq("time_end", "10:10")
            .limit(1)
            .execute()
            .data
            or []
        )
        if room_conflict or teacher_conflict:
            raise RuntimeError("Cannot restore Wednesday HR class: room or teacher is already occupied at that time.")

        # A deterministic UUID makes concurrent/repeated calls idempotent.
        wed_payload["id"] = "3d9f0d3e-6a4f-4fa6-87e5-6b2d2f9a1f01"
        sb.table("routines").upsert(wed_payload, on_conflict="id").execute()
        wed_added = True

    # Remove only the old code-only placeholder mapping when no routine row
    # anywhere still references MGT-2102.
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
