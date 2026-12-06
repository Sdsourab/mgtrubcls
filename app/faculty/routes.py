"""
UniSync Faculty Management Center.

Faculty can manage:
- Full batch/year/semester/session routine slots
- Room availability and bookings
- Extra classes
- Class cancellations
- Change history

All write operations require a verified Supabase access token and teacher/admin role.
"""

from datetime import datetime, date as date_type
from flask import Blueprint, jsonify, request, render_template

from core.authz import current_teacher_code, is_admin, require_profile
from core.excel_parser import COURSE_META
from core.supabase_client import get_supabase_admin

faculty_bp = Blueprint("faculty", __name__)

VALID_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
ROOMS = ["101", "201", "1001", "Computer Lab"]
SLOTS = [
    {"start": "09:00", "end": "10:10", "label": "09:00–10:10"},
    {"start": "10:15", "end": "11:25", "label": "10:15–11:25"},
    {"start": "11:30", "end": "12:40", "label": "11:30–12:40"},
    {"start": "13:35", "end": "14:45", "label": "13:35–14:45"},
    {"start": "14:50", "end": "16:00", "label": "14:50–16:00"},
]

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

DEFAULT_BATCHES = [
    {"program": "BBA", "year": 1, "semester": 1, "session": "2025-26"},
    {"program": "BBA", "year": 2, "semester": 1, "session": "2024-25"},
    {"program": "BBA", "year": 3, "semester": 1, "session": "2023-24"},
    {"program": "BBA", "year": 4, "semester": 1, "session": "2022-23"},
    {"program": "BBA", "year": 4, "semester": 2, "session": "2021-22"},
    {"program": "MBA", "year": 1, "semester": 1, "session": ""},
    {"program": "MBA", "year": 2, "semester": 2, "session": "2024-25"},
]


def _sb():
    return get_supabase_admin()


def _mapping_dict(sb):
    rows = sb.table("mappings").select("code,full_name,type").order("code").execute().data or []
    return {r["code"]: r for r in rows}


def _batch_notice(sb, profile, title, body, program, year, semester):
    try:
        sb.table("notices").insert({
            "author_id": profile["_auth_user_id"],
            "author_name": profile.get("full_name") or "Faculty",
            "title": title,
            "content": f"<p>{body}</p>",
            "content_text": body,
            "type": "general",
            "program": program,
            "target_year": int(year),
            "target_sem": int(semester),
            "is_draft": False,
            "pinned": False,
        }).execute()
    except Exception:
        pass

    try:
        from core.push import push_to_batch
        push_to_batch(
            program, int(year), int(semester),
            title=title, body=body, url="/academic/routine"
        )
    except Exception:
        pass


def _validate_batch(data):
    program = str(data.get("program") or "").strip()
    year = data.get("course_year", data.get("year"))
    semester = data.get("course_semester", data.get("semester"))
    session = str(data.get("session") or "").strip() or None

    if not program:
        raise ValueError("Program is required.")
    try:
        year = int(year)
        semester = int(semester)
    except (TypeError, ValueError):
        raise ValueError("Year and semester must be valid numbers.")
    if year < 1 or semester not in (1, 2):
        raise ValueError("Invalid year/semester.")
    return program, year, semester, session


def _validate_slot(data):
    day = str(data.get("day") or "").strip()
    room = str(data.get("room_no") or "").strip()
    start = str(data.get("time_start") or "").strip()
    end = str(data.get("time_end") or "").strip()

    if day not in VALID_DAYS:
        raise ValueError("Invalid class day.")
    if room not in ROOMS:
        raise ValueError("Invalid room.")
    if (start, end) not in {(s["start"], s["end"]) for s in SLOTS}:
        raise ValueError("Invalid time slot.")
    return day, room, start, end


def _resolve_course(code):
    code = str(code or "").strip().upper()
    if not code:
        raise ValueError("Course code is required.")
    return code


def _assert_course_batch(course_code, program, year, semester):
    meta = COURSE_META.get(course_code)
    if not meta:
        return None
    if meta[0] != program or int(meta[1]) != int(year) or int(meta[2]) != int(semester):
        raise ValueError(
            f"{course_code} belongs to {meta[0]} Year {meta[1]} Semester {meta[2]} "
            "in the canonical course map."
        )
    return meta


def _teacher_owns_course(sb, teacher_code, course_code):
    if not teacher_code:
        return False
    rows = (
        sb.table("routines")
        .select("id")
        .eq("teacher_code", teacher_code)
        .eq("course_code", course_code)
        .limit(1)
        .execute()
        .data
        or []
    )
    return bool(rows)


def _overlaps(start_a, end_a, start_b, end_b):
    return str(start_a) < str(end_b) and str(end_a) > str(start_b)


def _weekday(date_str):
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A")


def _room_conflicts(sb, day, room, start, end, exclude_id=None):
    rows = (
        sb.table("routines")
        .select("id,time_start,time_end,room_no,day")
        .eq("day", day)
        .eq("room_no", room)
        .execute()
        .data
        or []
    )
    for row in rows:
        if exclude_id and row.get("id") == exclude_id:
            continue
        if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
            return row

    return None


def _batch_time_conflict(sb, program, year, semester, day, start, end, exclude_id=None):
    rows = (
        sb.table("routines")
        .select("id,time_start,time_end,course_code")
        .eq("program", program)
        .eq("course_year", year)
        .eq("course_semester", semester)
        .eq("day", day)
        .execute()
        .data
        or []
    )
    for row in rows:
        if exclude_id and row.get("id") == exclude_id:
            continue
        if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
            return row
    return None


def _teacher_time_conflict(sb, teacher_code, day, start, end, exclude_id=None):
    if not teacher_code:
        return None
    rows = (
        sb.table("routines")
        .select("id,time_start,time_end,course_code,program,course_year,course_semester")
        .eq("teacher_code", teacher_code)
        .eq("day", day)
        .execute()
        .data
        or []
    )
    for row in rows:
        if exclude_id and row.get("id") == exclude_id:
            continue
        if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
            return row
    return None


def _active_booking_conflict(sb, booking_date, room, start, end, exclude_id=None):
    rows = (
        sb.table("class_changes")
        .select("id,type,change_date,time_start,time_end,room_no,reason,created_by,created_by_name")
        .eq("type", "room_booking")
        .eq("change_date", booking_date)
        .eq("room_no", room)
        .execute()
        .data
        or []
    )
    for row in rows:
        if exclude_id and row.get("id") == exclude_id:
            continue
        if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
            return row
    return None


def _extra_change_conflict(sb, booking_date, room, start, end):
    rows = (
        sb.table("class_changes")
        .select("id,type,time_start,time_end,room_no")
        .eq("change_date", booking_date)
        .eq("room_no", room)
        .execute()
        .data
        or []
    )
    for row in rows:
        if row.get("type") == "cancel":
            continue
        if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
            return row
    return None


def _cancelled_rows(sb, booking_date):
    return (
        sb.table("class_changes")
        .select("course_code,teacher_code,program,target_year,target_semester,change_date,time_start,time_end,room_no,type")
        .eq("change_date", booking_date)
        .eq("type", "cancel")
        .execute()
        .data
        or []
    )


def _is_cancelled_routine(row, cancelled_rows):
    for change in cancelled_rows:
        if (
            change.get("course_code") == row.get("course_code")
            and int(change.get("target_year") or 0) == int(row.get("course_year") or 0)
            and int(change.get("target_semester") or 0) == int(row.get("course_semester") or 0)
            and (
                not change.get("time_start")
                or (
                    change.get("time_start") == row.get("time_start")
                    and change.get("time_end") == row.get("time_end")
                    and change.get("room_no") == row.get("room_no")
                )
            )
            and (
                not change.get("teacher_code")
                or change.get("teacher_code") == row.get("teacher_code")
            )
        ):
            return True
    return False


@faculty_bp.route("/manage")
def manage_page():
    return render_template("faculty/manage.html")


@faculty_bp.route("/api/catalog")
def catalog():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = _sb()
    rows = sb.table("routines").select(
        "program,course_year,course_semester,session"
    ).execute().data or []

    batches = []
    seen = set()
    for item in DEFAULT_BATCHES:
        item = dict(item)
        item["label"] = (
            f"{item['program']} · Year {item['year']} · Sem {item['semester']} · "
            f"{item['session'] or 'No session'}"
        )
        batches.append(item)
        seen.add((item["program"], item["year"], item["semester"], item["session"]))

    for r in rows:
        key = (
            r.get("program"),
            int(r.get("course_year") or 0),
            int(r.get("course_semester") or 0),
            r.get("session") or "",
        )
        if key[0] and key not in seen:
            seen.add(key)
            batches.append({
                "program": key[0],
                "year": key[1],
                "semester": key[2],
                "session": key[3],
                "label": f"{key[0]} · Year {key[1]} · Sem {key[2]} · {key[3] or 'No session'}",
            })

    maps = _mapping_dict(sb)
    courses = [
        {"code": k, "full_name": v["full_name"]}
        for k, v in maps.items()
        if v.get("type") == "course"
    ]
    teachers = [
        {"code": k, "full_name": v["full_name"]}
        for k, v in maps.items()
        if v.get("type") == "teacher"
    ]

    own_courses = []
    teacher_code = current_teacher_code(profile)
    if teacher_code:
        own_rows = (
            sb.table("routines")
            .select("course_code")
            .eq("teacher_code", teacher_code)
            .execute()
            .data
            or []
        )
        own_set = {r.get("course_code") for r in own_rows}
        own_courses = [c for c in courses if c["code"] in own_set]

    my_slots = []
    if teacher_code:
        own_slot_rows = (
            sb.table("routines")
            .select("id,program,course_year,course_semester,session,day,time_start,time_end,room_no,course_code,teacher_code")
            .eq("teacher_code", teacher_code)
            .order("day")
            .order("time_start")
            .execute()
            .data
            or []
        )
        for row in own_slot_rows:
            my_slots.append({
                **row,
                "label": f"{row.get('course_code')} · {row.get('day')} {row.get('time_start')}–{row.get('time_end')} · Room {row.get('room_no')}",
            })

    # Booking options are derived from the authenticated faculty member's
    # actual routine assignments. Admins may see the complete course/session
    # catalog; teachers only receive courses assigned to their teacher code.
    booking_rows = sb.table("routines").select(
        "course_code,teacher_code,program,course_year,course_semester,session"
    ).execute().data or []
    if not is_admin(profile):
        booking_rows = [
            row for row in booking_rows
            if teacher_code and row.get("teacher_code") == teacher_code
        ]

    booking_course_codes = sorted({
        row.get("course_code") for row in booking_rows if row.get("course_code")
    })
    booking_courses = [
        {"code": code, "full_name": maps.get(code, {}).get("full_name", code)}
        for code in booking_course_codes
    ]
    booking_sessions = []
    seen_booking_sessions = set()
    for row in booking_rows:
        code = row.get("course_code")
        session_name = str(row.get("session") or "").strip()
        if not code or not session_name:
            continue
        item = (
            code,
            session_name,
            row.get("program"),
            int(row.get("course_year") or 0),
            int(row.get("course_semester") or 0),
        )
        if item in seen_booking_sessions:
            continue
        seen_booking_sessions.add(item)
        booking_sessions.append({
            "course_code": code,
            "session": session_name,
            "program": row.get("program"),
            "year": int(row.get("course_year") or 0),
            "semester": int(row.get("course_semester") or 0),
        })

    return jsonify({
        "success": True,
        "batches": batches,
        "courses": sorted(courses, key=lambda x: x["code"]),
        "teachers": sorted(teachers, key=lambda x: x["code"]),
        "my_courses": sorted(own_courses, key=lambda x: x["code"]),
        "my_slots": my_slots,
        "booking_courses": booking_courses,
        "booking_sessions": booking_sessions,
        "rooms": ROOMS,
        "slots": SLOTS,
        "days": VALID_DAYS,
        "role": profile.get("role"),
        "teacher_code": teacher_code,
    })


@faculty_bp.route("/api/routines")
def routines():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = _sb()
    q = sb.table("routines").select("*")

    program = request.args.get("program", "").strip()
    year = request.args.get("year", "").strip()
    semester = request.args.get("semester", "").strip()
    session = request.args.get("session", "").strip()

    if program:
        q = q.eq("program", program)
    if year:
        q = q.eq("course_year", int(year))
    if semester:
        q = q.eq("course_semester", int(semester))
    if session:
        q = q.eq("session", session)

    rows = q.order("day").order("time_start").order("room_no").execute().data or []
    maps = _mapping_dict(sb)
    for row in rows:
        row["course_name"] = maps.get(row.get("course_code"), {}).get("full_name", row.get("course_code"))
        row["teacher_name"] = maps.get(row.get("teacher_code"), {}).get("full_name", row.get("teacher_code"))
    return jsonify({"success": True, "data": rows})


@faculty_bp.route("/api/routine-slot", methods=["POST"])
def upsert_routine():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    data = request.get_json() or {}
    sb = _sb()

    try:
        program, year, semester, session = _validate_batch(data)
        day, room, start, end = _validate_slot(data)
        course_code = _resolve_course(data.get("course_code"))
        teacher_code = str(data.get("teacher_code") or "").strip().upper()

        if not teacher_code:
            raise ValueError("Teacher is required.")

        maps = _mapping_dict(sb)
        if teacher_code not in maps or maps[teacher_code].get("type") != "teacher":
            raise ValueError("Unknown teacher code.")

        meta = _assert_course_batch(course_code, program, year, semester)
        if session is None and meta:
            session = meta[3] or None

        routine_id = str(data.get("routine_id") or "").strip() or None

        existing = None
        if routine_id:
            existing_resp = (
                sb.table("routines").select("*").eq("id", routine_id).single().execute()
            )
            existing = existing_resp.data or None
            if not existing:
                return jsonify({"error": "Routine slot not found"}), 404

        teacher_code_current = current_teacher_code(profile)
        if not is_admin(profile):
            if existing and existing.get("teacher_code") != teacher_code_current:
                return jsonify({"error": "You can only edit your own assigned routine slots."}), 403
            if teacher_code != teacher_code_current:
                return jsonify({"error": "You can only assign your own faculty code."}), 403

        batch_conflict = _batch_time_conflict(
            sb, program, year, semester, day, start, end, routine_id
        )
        if batch_conflict:
            raise ValueError(
                f"Batch already has {batch_conflict.get('course_code')} at this time."
            )

        room_conflict = _room_conflicts(sb, day, room, start, end, routine_id)
        if room_conflict:
            raise ValueError(
                f"Room {room} is already occupied at this time."
            )

        teacher_conflict = _teacher_time_conflict(
            sb, teacher_code, day, start, end, routine_id
        )
        if teacher_conflict:
            raise ValueError(
                f"{teacher_code} already has {teacher_conflict.get('course_code')} at this time."
            )

        payload = {
            "day": day,
            "room_no": room,
            "time_slot": f"{start}-{end}",
            "time_start": start,
            "time_end": end,
            "course_code": course_code,
            "teacher_code": teacher_code,
            "session": session,
            "program": program,
            "course_year": year,
            "course_semester": semester,
            "effective_from": data.get("effective_from") or "2026-11-22",
        }

        if routine_id:
            sb.table("routines").update(payload).eq("id", routine_id).execute()
            action = "updated"
        else:
            resp = sb.table("routines").insert(payload).execute()
            routine_id = resp.data[0]["id"] if resp.data else None
            action = "created"

        if data.get("notify_batch") is True:
            _batch_notice(
                sb, profile,
                "Routine Updated",
                f"{course_code} has been {action} on {day} at {start}–{end} in Room {room}.",
                program, year, semester
            )

        return jsonify({
            "success": True,
            "action": action,
            "routine_id": routine_id,
            "batch": {"program": program, "year": year, "semester": semester, "session": session},
        }), 201 if action == "created" else 200

    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@faculty_bp.route("/api/change-slot", methods=["POST"])
def change_slot():
    """Change one existing class slot's day/time/room without changing its course/batch."""
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    data = request.get_json() or {}
    routine_id = str(data.get("routine_id") or "").strip()
    if not routine_id:
        return jsonify({"success": False, "error": "Routine slot is required."}), 400

    sb = _sb()
    try:
        existing = (
            sb.table("routines").select("*").eq("id", routine_id).single().execute().data
        )
    except Exception:
        existing = None
    if not existing:
        return jsonify({"success": False, "error": "Routine slot not found."}), 404

    teacher_code = current_teacher_code(profile)
    if not is_admin(profile) and existing.get("teacher_code") != teacher_code:
        return jsonify({"success": False, "error": "You can only change your own assigned class."}), 403

    day = str(data.get("day") or existing.get("day") or "").strip()
    room = str(data.get("room_no") or existing.get("room_no") or "").strip()
    start = str(data.get("time_start") or existing.get("time_start") or "").strip()
    end = str(data.get("time_end") or existing.get("time_end") or "").strip()
    reason = str(data.get("reason") or "").strip()

    try:
        if day not in VALID_DAYS or room not in ROOMS:
            raise ValueError("Choose a valid day and room.")
        if (start, end) not in {(s["start"], s["end"]) for s in SLOTS}:
            raise ValueError("Choose an official UniSync time slot.")

        batch_conflict = _batch_time_conflict(
            sb, existing.get("program") or "BBA",
            int(existing.get("course_year") or 1),
            int(existing.get("course_semester") or 1),
            day, start, end, routine_id
        )
        if batch_conflict:
            return jsonify({"success": False, "error": f"Batch already has {batch_conflict.get('course_code')} at this time."}), 409

        room_conflict = _room_conflicts(sb, day, room, start, end, routine_id)
        if room_conflict:
            return jsonify({"success": False, "error": f"Room {room} is already occupied at this time."}), 409

        teacher_conflict = _teacher_time_conflict(
            sb, existing.get("teacher_code") or teacher_code,
            day, start, end, routine_id
        )
        if teacher_conflict:
            return jsonify({"success": False, "error": f"{existing.get('teacher_code')} already has {teacher_conflict.get('course_code')} at this time."}), 409

        update = {
            "day": day,
            "room_no": room,
            "time_start": start,
            "time_end": end,
            "time_slot": f"{start}-{end}",
        }
        sb.table("routines").update(update).eq("id", routine_id).execute()

        course = existing.get("course_code") or "Class"
        notice = (
            f"{course} moved to {day} {start}–{end}, Room {room}."
            + (f" {reason}" if reason else "")
        )
        _batch_notice(
            sb, profile, "Class Schedule Updated", notice,
            existing.get("program") or "BBA",
            int(existing.get("course_year") or 1),
            int(existing.get("course_semester") or 1),
        )
        return jsonify({"success": True, "data": update})
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@faculty_bp.route("/api/routine-slot/<routine_id>", methods=["DELETE"])
def delete_routine(routine_id):
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = _sb()
    try:
        row = (
            sb.table("routines").select("*").eq("id", routine_id).single().execute().data
        )
        if not row:
            return jsonify({"error": "Routine slot not found"}), 404

        if not is_admin(profile):
            teacher_code = current_teacher_code(profile)
            if row.get("teacher_code") != teacher_code:
                return jsonify({"error": "You can only delete your own assigned routine slots."}), 403

        sb.table("routines").delete().eq("id", routine_id).execute()

        if request.args.get("notify") == "1":
            _batch_notice(
                sb, profile, "Routine Updated",
                f"{row.get('course_code')} on {row.get('day')} {row.get('time_start')} was removed from the routine.",
                row.get("program"), row.get("course_year"), row.get("course_semester")
            )

        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@faculty_bp.route("/api/room-availability")
def room_availability():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    date_str = request.args.get("date", "").strip()
    if not date_str:
        return jsonify({"error": "date is required"}), 400

    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "Invalid date"}), 400

    day = _weekday(date_str)
    sb = _sb()
    cancelled_rows = _cancelled_rows(sb, date_str)

    routines = sb.table("routines").select(
        "id,room_no,time_start,time_end,course_code,program,course_year,course_semester,day"
    ).eq("day", day).execute().data or []

    bookings = (
        sb.table("class_changes")
        .select("*")
        .eq("type", "room_booking")
        .eq("change_date", date_str)
        .execute()
        .data
        or []
    )

    try:
        extras = (
            sb.table("class_changes")
            .select("*")
            .eq("change_date", date_str)
            .eq("type", "extra")
            .execute()
            .data
            or []
        )
    except Exception:
        extras = []

    result = []
    for room in ROOMS:
        slots = []
        for slot in SLOTS:
            busy = None
            for row in routines:
                if row.get("room_no") != room or row.get("day") != day:
                    continue
                if _is_cancelled_routine(row, cancelled_rows):
                    continue
                if _overlaps(slot["start"], slot["end"], row.get("time_start", ""), row.get("time_end", "")):
                    busy = {
                        "source": "routine",
                        "course_code": row.get("course_code"),
                        "program": row.get("program"),
                        "year": row.get("course_year"),
                        "semester": row.get("course_semester"),
                    }
                    break

            if not busy:
                for row in extras:
                    if row.get("room_no") != room:
                        continue
                    if _overlaps(slot["start"], slot["end"], row.get("time_start", ""), row.get("time_end", "")):
                        busy = {
                            "source": "extra",
                            "course_code": row.get("course_code"),
                            "reason": row.get("reason") or "",
                        }
                        break

            if not busy:
                for row in bookings:
                    if _overlaps(slot["start"], slot["end"], row.get("time_start", ""), row.get("time_end", "")):
                        busy = {
                            "source": "booking",
                            "purpose": row.get("reason") or row.get("purpose") or "",
                            "created_by_name": row.get("created_by_name") or "",
                        }
                        break

            slots.append({
                **slot,
                "free": busy is None,
                "busy": busy,
            })
        result.append({
            "room_no": room,
            "free_count": sum(1 for s in slots if s["free"]),
            "slots": slots,
        })

    return jsonify({
        "success": True,
        "date": date_str,
        "day": day,
        "rooms": result,
        "bookings": bookings,
    })


@faculty_bp.route("/api/room-bookings", methods=["GET"])
def list_bookings():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    start = request.args.get("from", "").strip()
    end = request.args.get("to", "").strip()
    sb = _sb()
    # "My Active Room Bookings" must be scoped by the verified auth identity,
    # not by a possibly stale client-side localStorage user id.
    q = (
        sb.table("class_changes")
        .select("*")
        .eq("type", "room_booking")
        .eq("created_by", profile["_auth_user_id"])
    )
    if start:
        q = q.gte("change_date", start)
    if end:
        q = q.lte("change_date", end)
    rows = q.order("change_date").order("time_start").execute().data or []

    for row in rows:
        row["booking_date"] = row.get("change_date")
        row["purpose"] = row.get("reason") or ""
        row["status"] = "active"
    return jsonify({"success": True, "data": rows})


@faculty_bp.route("/api/room-bookings", methods=["POST"])
def create_booking():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    data = request.get_json() or {}
    date_str = str(data.get("booking_date") or "").strip()
    room = str(data.get("room_no") or "").strip()
    start = str(data.get("time_start") or "").strip()
    end = str(data.get("time_end") or "").strip()
    purpose = str(data.get("purpose") or "").strip()
    program = str(data.get("program") or "").strip() or None
    year = data.get("year")
    semester = data.get("semester")
    course_code = str(data.get("course_code") or "").strip().upper() or None
    session = str(data.get("session") or "").strip() or None

    if not date_str or room not in ROOMS or not purpose:
        return jsonify({"error": "Date, room and purpose are required."}), 400
    if (start, end) not in {(s["start"], s["end"]) for s in SLOTS}:
        return jsonify({"error": "Please use an official UniSync time slot."}), 400

    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        year = int(year) if year not in (None, "") else None
        semester = int(semester) if semester not in (None, "") else None
    except ValueError:
        return jsonify({"error": "Invalid date/year/semester."}), 400

    sb = _sb()

    try:
        # A selected course must belong to the signed-in teacher. The session
        # must also be one of that teacher's sessions for the selected course.
        if course_code:
            teacher_code = current_teacher_code(profile)
            assignment_query = (
                sb.table("routines")
                .select("course_code,teacher_code,program,course_year,course_semester,session")
                .eq("course_code", course_code)
            )
            if not is_admin(profile):
                if not teacher_code:
                    return jsonify({"error": "Your faculty code is not linked to a routine."}), 403
                assignment_query = assignment_query.eq("teacher_code", teacher_code)

            assigned_rows = assignment_query.execute().data or []
            if not assigned_rows:
                return jsonify({"error": "This course is not assigned to your faculty profile."}), 403

            available_sessions = sorted({
                str(row.get("session") or "").strip()
                for row in assigned_rows
                if str(row.get("session") or "").strip()
            })
            if session and session not in available_sessions:
                return jsonify({"error": "The selected session is not assigned to this course."}), 400
            if not session:
                if len(available_sessions) == 1:
                    session = available_sessions[0]
                elif len(available_sessions) > 1:
                    return jsonify({"error": "Please select the course session."}), 400

            matching_rows = [
                row for row in assigned_rows
                if not session or str(row.get("session") or "").strip() == session
            ]
            if matching_rows:
                batch = matching_rows[0]
                program = batch.get("program") or program
                year = int(batch.get("course_year") or year or 0) or year
                semester = int(batch.get("course_semester") or semester or 0) or semester
        elif session:
            return jsonify({"error": "Select a course before selecting its session."}), 400

        conflict = _active_booking_conflict(sb, date_str, room, start, end)
        if conflict:
            return jsonify({"error": "This room is already booked at that time."}), 409

        routine_rows = (
            sb.table("routines")
            .select("id,room_no,time_start,time_end,course_code,teacher_code,program,course_year,course_semester")
            .eq("day", _weekday(date_str))
            .eq("room_no", room)
            .execute()
            .data
            or []
        )
        cancelled_rows = _cancelled_rows(sb, date_str)
        for row in routine_rows:
            if _is_cancelled_routine(row, cancelled_rows):
                continue
            if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
                return jsonify({"error": "This room is occupied by a regular class at that time."}), 409

        extra_conflict = _extra_change_conflict(sb, date_str, room, start, end)
        if extra_conflict:
            return jsonify({"error": "This room already has an extra class at that time."}), 409

        payload = {
            "type": "room_booking",
            "course_code": course_code,
            "program": program,
            "target_year": year,
            "target_semester": semester,
            "session": session,
            "change_date": date_str,
            "time_start": start,
            "time_end": end,
            "room_no": room,
            "reason": purpose,
            "created_by": profile["_auth_user_id"],
            "created_by_name": profile.get("full_name") or "Faculty",
        }
        resp = sb.table("class_changes").insert(payload).execute()
        row = resp.data[0] if resp.data else payload
        row["booking_date"] = date_str
        row["purpose"] = purpose
        row["status"] = "active"
        return jsonify({
            "success": True,
            "message": "Room booked successfully.",
            "data": row,
        }), 201

    except Exception as exc:
        error_text = str(exc)
        if (
            "class_changes_type_check" in error_text
            or "23514" in error_text
            or ("column" in error_text.lower() and "session" in error_text.lower())
        ):
            return jsonify({
                "success": False,
                "error": "Room booking database update is required. Apply supabase_migrations/2026-12-06_ROOM_BOOKING_TYPE_AND_SESSION.sql in Supabase SQL Editor, then retry."
            }), 503
        return jsonify({"success": False, "error": error_text}), 500


@faculty_bp.route("/api/room-bookings/<booking_id>", methods=["DELETE"])
def delete_booking(booking_id):
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = _sb()
    try:
        row = (
            sb.table("class_changes")
            .select("*")
            .eq("id", booking_id)
            .eq("type", "room_booking")
            .single()
            .execute()
            .data
        )
        if not row:
            return jsonify({"error": "Booking not found"}), 404

        if not is_admin(profile) and row.get("created_by") != profile["_auth_user_id"]:
            return jsonify({"error": "You can only cancel your own booking."}), 403

        sb.table("class_changes").delete().eq("id", booking_id).execute()
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@faculty_bp.route("/api/class-changes")
def class_changes():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = _sb()
    from_date = request.args.get("from", date_type.today().isoformat())
    to_date = request.args.get("to", "").strip()
    q = (
        sb.table("class_changes")
        .select("*")
        .gte("change_date", from_date)
        .order("change_date")
    )
    if to_date:
        q = q.lte("change_date", to_date)
    rows = q.execute().data or []
    return jsonify({"success": True, "data": rows})


@faculty_bp.route("/api/class-changes/cancel", methods=["POST"])
def cancel_class():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    data = request.get_json() or {}
    routine_id = str(data.get("routine_id") or "").strip()
    change_date = str(data.get("change_date") or "").strip()
    reason = str(data.get("reason") or "").strip()

    if not routine_id or not change_date:
        return jsonify({"error": "Specific routine slot and date are required."}), 400

    sb = _sb()
    try:
        routine = sb.table("routines").select("*").eq("id", routine_id).single().execute().data
    except Exception:
        routine = None

    if not routine:
        return jsonify({"error": "Routine slot not found."}), 404

    teacher_code = current_teacher_code(profile)
    if not is_admin(profile) and routine.get("teacher_code") != teacher_code:
        return jsonify({"error": "You can only cancel your own assigned class."}), 403

    payload = {
        "type": "cancel",
        "course_code": routine.get("course_code"),
        "teacher_code": routine.get("teacher_code"),
        "program": routine.get("program") or "BBA",
        "target_year": int(routine.get("course_year") or 1),
        "target_semester": int(routine.get("course_semester") or 1),
        "change_date": change_date,
        "time_start": routine.get("time_start"),
        "time_end": routine.get("time_end"),
        "room_no": routine.get("room_no"),
        "reason": reason,
        "created_by": profile["_auth_user_id"],
        "created_by_name": profile.get("full_name") or "Faculty",
    }

    try:
        duplicate = (
            sb.table("class_changes").select("id")
            .eq("type", "cancel")
            .eq("course_code", routine.get("course_code"))
            .eq("change_date", change_date)
            .eq("time_start", routine.get("time_start"))
            .eq("time_end", routine.get("time_end"))
            .eq("room_no", routine.get("room_no"))
            .limit(1).execute().data or []
        )
        if duplicate:
            return jsonify({"error": "This exact class is already cancelled for that date."}), 409
    except Exception:
        pass

    try:
        resp = sb.table("class_changes").insert(payload).execute()
        _batch_notice(
            sb, profile, "Class Cancelled",
            f"{routine.get('course_code')} on {change_date} at {routine.get('time_start')}–{routine.get('time_end')} "
            f"in Room {routine.get('room_no')} was cancelled. {reason}".strip(),
            routine.get("program"), routine.get("course_year"), routine.get("course_semester")
        )
        return jsonify({"success": True, "data": resp.data}), 201
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@faculty_bp.route("/api/class-changes/extra", methods=["POST"])
def extra_class():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    data = request.get_json() or {}
    routine_id = str(data.get("routine_id") or "").strip()
    date_str = str(data.get("change_date") or "").strip()
    start = str(data.get("time_start") or "").strip()
    end = str(data.get("time_end") or "").strip()
    room = str(data.get("room_no") or "").strip()
    reason = str(data.get("reason") or "").strip()

    if not routine_id or not date_str or not room:
        return jsonify({"error": "Source class, date and room are required."}), 400
    if room not in ROOMS or (start, end) not in {(s["start"], s["end"]) for s in SLOTS}:
        return jsonify({"error": "Use an official room and time slot."}), 400

    sb = _sb()
    try:
        source = sb.table("routines").select("*").eq("id", routine_id).single().execute().data
    except Exception:
        source = None
    if not source:
        return jsonify({"error": "Source routine slot not found."}), 404

    teacher_code = current_teacher_code(profile)
    if not is_admin(profile) and source.get("teacher_code") != teacher_code:
        return jsonify({"error": "You can only add extra classes for your assigned class."}), 403

    try:
        booking_conflict = _active_booking_conflict(sb, date_str, room, start, end)
        if booking_conflict:
            return jsonify({"error": "Room is already booked at that time."}), 409

        routine_rows = (
            sb.table("routines")
            .select("id,room_no,time_start,time_end,course_code,program,course_year,course_semester")
            .eq("day", _weekday(date_str)).eq("room_no", room)
            .execute().data or []
        )
        cancelled_rows = _cancelled_rows(sb, date_str)
        for row in routine_rows:
            if _is_cancelled_routine(row, cancelled_rows):
                continue
            if _overlaps(start, end, row.get("time_start", ""), row.get("time_end", "")):
                return jsonify({"error": "Room is occupied by a regular class."}), 409

        extra_conflict = _extra_change_conflict(sb, date_str, room, start, end)
        if extra_conflict:
            return jsonify({"error": "Another extra class already uses this room at that time."}), 409

        payload = {
            "type": "extra",
            "course_code": source.get("course_code"),
            "teacher_code": source.get("teacher_code"),
            "program": source.get("program") or "BBA",
            "target_year": int(source.get("course_year") or 1),
            "target_semester": int(source.get("course_semester") or 1),
            "change_date": date_str,
            "time_start": start,
            "time_end": end,
            "room_no": room,
            "reason": reason,
            "created_by": profile["_auth_user_id"],
            "created_by_name": profile.get("full_name") or "Faculty",
        }

        resp = sb.table("class_changes").insert(payload).execute()

        _batch_notice(
            sb, profile, "Extra Class Added",
            f"{source.get('course_code')} extra class: {date_str} {start}–{end}, Room {room}. {reason}".strip(),
            source.get("program"), source.get("course_year"), source.get("course_semester")
        )
        return jsonify({"success": True, "data": resp.data}), 201

    except RuntimeError as exc:
        return jsonify({"success": False, "error": str(exc)}), 503
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


