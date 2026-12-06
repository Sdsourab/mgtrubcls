"""
Targeted, idempotent repairs for known routine data corrections.

This module deliberately avoids full-table reseeds. Each repair is scoped
to a uniquely identified routine slot and refuses to proceed if the slot
is ambiguous or duplicated.
"""


def repair_sunday_pkp_statistics(sb):
    """
    Correct the Sunday 09:00–10:10 PKP class in Room 201:
      MGT-2102 -> GED-2102 (Statistics-I)

    Canonical batch metadata:
      BBA / Year 2 / Semester 1 / Session 2024-25

    Safe to call repeatedly. It never inserts or deletes routine rows.
    """
    # Ensure the correct foreign-key/display mapping exists before changing
    # the routine row. Avoid a write on normal reads when it is already correct.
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

    slot = (
        sb.table("routines")
        .select("id,course_code,program,course_year,course_semester,session")
        .eq("day", "Sunday")
        .eq("room_no", "201")
        .eq("time_start", "09:00")
        .eq("time_end", "10:10")
        .eq("teacher_code", "PKP")
    )

    wrong_rows = slot.eq("course_code", "MGT-2102").limit(2).execute().data or []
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
        raise RuntimeError(
            "Sunday Room 201 09:00–10:10 PKP routine slot is duplicated; "
            "manual review is required."
        )
    if wrong_rows and correct_rows:
        raise RuntimeError(
            "Both MGT-2102 and GED-2102 exist in the same Sunday PKP slot; "
            "refusing to create or preserve a duplicate."
        )

    target = wrong_rows[0] if wrong_rows else (correct_rows[0] if correct_rows else None)
    updated = False
    if target:
        expected = {
            "course_code": "GED-2102",
            "program": "BBA",
            "course_year": 2,
            "course_semester": 1,
            "session": "2024-25",
        }
        actual = {key: target.get(key) for key in expected}
        if actual != expected:
            sb.table("routines").update(expected).eq("id", target["id"]).execute()
            updated = True

    # Remove only the old code-only placeholder mapping, and only when no
    # routine row anywhere still references MGT-2102.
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
        "slot_found": bool(target),
        "corrected": updated or bool(wrong_rows),
        "teacher_code": "PKP",
        "course_code": "GED-2102",
        "course_name": "Statistics-I",
        "program": "BBA",
        "course_year": 2,
        "course_semester": 1,
        "session": "2024-25",
        "removed_legacy_mapping": removed_legacy_mapping,
    }
