"""
UniSync Teacher Portal — verified faculty identity.
"""
from flask import Blueprint, jsonify, request, render_template
from core.supabase_client import get_supabase_admin
from core.excel_parser import COURSE_META
from core.authz import current_teacher_code, require_profile
from core.routine_integrity import repair_sunday_pkp_statistics

teachers_bp = Blueprint("teachers", __name__)

def _mapping(sb):
    try:
        rows = sb.table("mappings").select("code,full_name,type").execute().data or []
        return {r["code"]: r["full_name"] for r in rows}
    except Exception:
        return {}

def _fmt12h(t):
    try:
        h, m = map(int, str(t).split(":"))
        return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"
    except Exception:
        return t or ""

def _teacher_rows(sb, teacher_code):
    if not teacher_code:
        return []
    repair_sunday_pkp_statistics(sb)
    rows = sb.table("routines").select("*").eq("teacher_code", teacher_code).order("day").order("time_start").execute().data or []
    mp = _mapping(sb)
    order = {"Sunday":0,"Monday":1,"Tuesday":2,"Wednesday":3,"Thursday":4}
    rows.sort(key=lambda r: (order.get(r.get("day"),99), r.get("time_start","")))
    for row in rows:
        row["course_name"] = mp.get(row.get("course_code",""), row.get("course_code",""))
        row["time_start_12h"] = _fmt12h(row.get("time_start",""))
        row["time_end_12h"] = _fmt12h(row.get("time_end",""))
        row["batch_label"] = f'{row.get("program") or "BBA"} · Year {row.get("course_year") or "—"} · Semester {row.get("course_semester") or "—"}'
    return rows

@teachers_bp.route("/profile")
def teacher_profile_page():
    return render_template("teachers/profile.html")

@teachers_bp.route("/api/profile", methods=["GET"])
def get_teacher_profile():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err

    sb = get_supabase_admin()
    tp = dict(profile.get("_teacher_profile") or {})

    # Some existing UniSync databases may have only the original
    # teacher_profiles columns. Keep the profile API resilient:
    # derive the verified faculty code from the teacher mapping when
    # optional teacher_profiles data is missing.
    teacher_code = (tp.get("teacher_code") or "").strip().upper()
    if not teacher_code:
        try:
            mapped = (
                sb.table("mappings")
                .select("code,full_name")
                .eq("type", "teacher")
                .eq("full_name", profile.get("full_name") or "")
                .limit(1)
                .execute()
                .data
                or []
            )
            if mapped:
                teacher_code = (mapped[0].get("code") or "").strip().upper()
        except Exception:
            pass

    if teacher_code:
        tp["teacher_code"] = teacher_code

    schedule = []
    schedule_error = ""
    try:
        schedule = _teacher_rows(sb, teacher_code)
    except Exception as exc:
        schedule_error = str(exc)

    unique_courses = {}
    unique_batches = {}
    unique_rooms = {}
    weekly_minutes = 0
    for row in schedule:
        code = row.get("course_code") or ""
        if code:
            unique_courses[code] = {
                "code": code,
                "name": row.get("course_name") or code,
            }

        key = (
            row.get("program"),
            row.get("course_year"),
            row.get("course_semester"),
            row.get("session"),
        )
        unique_batches[str(key)] = {
            "program": row.get("program") or "",
            "year": row.get("course_year"),
            "semester": row.get("course_semester"),
            "session": row.get("session") or "",
            "label": row.get("batch_label") or "",
        }

        room = row.get("room_no") or ""
        if room:
            unique_rooms[room] = unique_rooms.get(room, 0) + 1

        try:
            sh, sm = map(int, str(row.get("time_start") or "00:00").split(":"))
            eh, em = map(int, str(row.get("time_end") or "00:00").split(":"))
            weekly_minutes += max(0, (eh * 60 + em) - (sh * 60 + sm))
        except Exception:
            pass

    active_days = [
        day for day in ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]
        if any(r.get("day") == day for r in schedule)
    ]

    return jsonify({
        "success": True,
        "base": {
            "id": profile["_auth_user_id"],
            "full_name": profile.get("full_name") or "",
            "email": profile.get("email") or "",
            "role": profile.get("role") or "teacher",
            "dept": profile.get("dept") or "Management",
        },
        "profile": tp,
        "schedule": schedule,
        "stats": {
            "classes_per_week": len(schedule),
            "course_count": len(unique_courses),
            "batch_count": len(unique_batches),
            "active_day_count": len(active_days),
            "active_days": active_days,
            "weekly_minutes": weekly_minutes,
            "weekly_hours": round(weekly_minutes / 60, 1),
            "rooms": [{"room": room, "classes": count} for room, count in unique_rooms.items()],
            "courses": list(unique_courses.values()),
            "batches": list(unique_batches.values()),
        },
        "meta": {
            "schedule_available": bool(schedule),
            "schedule_error": schedule_error,
            "source": "verified faculty code + active routine",
        },
    })

@teachers_bp.route("/api/profile", methods=["PATCH"])
def update_teacher_profile():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err
    data = request.get_json() or {}
    sb = get_supabase_admin()
    user_id = profile["_auth_user_id"]
    existing = profile.get("_teacher_profile") or {}

    payload = {
        "user_id": user_id,
        "degree": (data.get("degree") or "").strip(),
        "designation": (data.get("designation") or "").strip(),
        "bio": (data.get("bio") or "").strip(),
        "teacher_code": (existing.get("teacher_code") or "").strip().upper(),
    }
    if profile.get("role") == "admin" and data.get("teacher_code"):
        payload["teacher_code"] = str(data["teacher_code"]).strip().upper()

    try:
        sb.table("teacher_profiles").upsert(payload, on_conflict="user_id").execute()
        if data.get("full_name"):
            sb.table("profiles").update({"full_name": str(data["full_name"]).strip()}).eq("id", user_id).execute()
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

@teachers_bp.route("/api/schedule", methods=["GET"])
def get_teacher_schedule():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err
    requested = (request.args.get("teacher_code") or "").strip().upper()
    own_code = current_teacher_code(profile)
    teacher_code = requested if (profile.get("role") == "admin" and requested) else own_code
    day = (request.args.get("day") or "").strip()
    try:
        rows = _teacher_rows(get_supabase_admin(), teacher_code)
        if day:
            rows = [r for r in rows if r.get("day") == day]
        return jsonify({"success": True, "data": rows})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

@teachers_bp.route("/api/assign-course", methods=["POST"])
def assign_course():
    profile, err = require_profile(("teacher", "admin"))
    if err:
        return err
    teacher_code = current_teacher_code(profile)
    if not teacher_code:
        return jsonify({"error": "Your faculty code is not configured."}), 400
    data = request.get_json() or {}
    sb = get_supabase_admin()
    routine_id = (data.get("routine_id") or "").strip()
    try:
        if routine_id:
            target = sb.table("routines").select("id").eq("id", routine_id).single().execute().data
            if not target:
                return jsonify({"error": "Routine slot not found"}), 404
            sb.table("routines").update({"teacher_code": teacher_code}).eq("id", routine_id).execute()
            return jsonify({"success": True, "action": "updated"})
        required = ["day","time_start","time_end","course_code","room_no"]
        missing = [f for f in required if not data.get(f)]
        if missing:
            return jsonify({"error": f'Missing fields: {", ".join(missing)}'}), 400
        code = str(data["course_code"]).strip().upper()
        meta = COURSE_META.get(code, ("",0,0,""))
        if meta[0]:
            program, course_year, course_semester, session = meta[0], meta[1], meta[2], meta[3] or None
        else:
            program = str(data.get("program","")).strip()
            course_year = int(data.get("course_year",0))
            course_semester = int(data.get("course_semester",0))
            session = data.get("session") or None
            if not program or course_year <= 0 or course_semester <= 0:
                return jsonify({"error":"Unknown course; provide batch details explicitly"}), 400
        payload = {
            "day":data["day"],"time_start":data["time_start"],"time_end":data["time_end"],
            "time_slot":f'{data["time_start"]}-{data["time_end"]}',
            "room_no":data["room_no"],"course_code":code,"teacher_code":teacher_code,
            "program":program,"course_year":course_year,"course_semester":course_semester,
            "session":session,"effective_from":data.get("effective_from") or "2026-11-22"
        }
        resp = sb.table("routines").insert(payload).execute()
        return jsonify({"success":True,"action":"created","data":resp.data}), 201
    except Exception as exc:
        return jsonify({"success":False,"error":str(exc)}), 500

@teachers_bp.route("/api/cancel-class", methods=["POST"])
def teacher_cancel_class():
    profile, err = require_profile(("teacher","admin"))
    if err:
        return err
    data = request.get_json() or {}
    teacher_code = current_teacher_code(profile)
    course_code = (data.get("course_code") or "").strip().upper()
    change_date = (data.get("change_date") or "").strip()
    if not course_code or not change_date:
        return jsonify({"error":"course_code and change_date are required"}), 400
    sb = get_supabase_admin()
    check = sb.table("routines").select("id").eq("teacher_code", teacher_code).eq("course_code", course_code).execute().data or []
    if not check and teacher_code:
        return jsonify({"error":"You are not assigned to this course"}), 403
    program = data.get("program","BBA")
    year = int(data.get("year",1))
    semester = int(data.get("semester",1))
    reason = (data.get("reason") or "").strip()
    teacher_name = profile.get("full_name") or "Teacher"
    try:
        sb.table("class_changes").insert({
            "type":"cancel","course_code":course_code,"teacher_code":teacher_code,
            "program":program,"target_year":year,"target_semester":semester,
            "change_date":change_date,"reason":reason,
            "created_by":profile["_auth_user_id"],"created_by_name":teacher_name
        }).execute()
        try:
            m = sb.table("mappings").select("full_name").eq("code",course_code).execute()
            course_name = (m.data[0]["full_name"] if m.data else course_code)
        except Exception:
            course_name = course_code
        try:
            sb.table("notices").insert({
                "author_id":profile["_auth_user_id"],"author_name":teacher_name,
                "title":f"Class Cancelled: {course_name} — {change_date}",
                "content":f"<p><strong>{course_name}</strong> class on <strong>{change_date}</strong> has been <strong style='color:#e53e3e'>cancelled</strong> by {teacher_name}.</p>"+(f"<p><em>Reason: {reason}</em></p>" if reason else ""),
                "content_text":f"{course_name} class cancelled on {change_date}. {reason}",
                "type":"class_cancel","program":program,"target_year":year,"target_sem":semester,
                "is_draft":False,"pinned":False
            }).execute()
        except Exception:
            pass
        return jsonify({"success":True,"message":"Class cancelled and batch notified."})
    except Exception as exc:
        return jsonify({"success":False,"error":str(exc)}), 500
