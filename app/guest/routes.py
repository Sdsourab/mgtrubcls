from flask import Blueprint, jsonify, request, render_template
from core.supabase_client import get_supabase_admin
from core.routine_integrity import repair_sunday_pkp_statistics

guest_bp = Blueprint('guest', __name__)


# ── Pages ─────────────────────────────────────────────────────────────────────

@guest_bp.route('/')
def home():
    return render_template('guest/home.html')

@guest_bp.route('/faculty-finder')
def faculty_finder():
    return render_template('guest/faculty_finder.html')

@guest_bp.route('/room-availability')
def room_availability():
    return render_template('guest/room_availability.html')


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_mappings(sb):
    """Return a dict {code: full_name} for fast lookup."""
    resp = sb.table('mappings').select('code,full_name').execute()
    return {row['code']: row['full_name'] for row in (resp.data or [])}


# ── APIs ──────────────────────────────────────────────────────────────────────

@guest_bp.route('/api/all-teachers', methods=['GET'])
def get_all_teachers():
    """Return all teachers — no auth needed."""
    sb = get_supabase_admin()
    try:
        resp = sb.table('mappings').select('*').eq('type', 'teacher').order('full_name').execute()
        return jsonify({'success': True, 'data': resp.data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@guest_bp.route('/api/faculty-schedule', methods=['GET'])
def get_faculty_schedule():
    """Return full weekly schedule for a teacher, with course names enriched."""
    code = request.args.get('code', '').strip().upper()
    if not code:
        return jsonify({'success': False, 'error': 'teacher code required'}), 400

    sb = get_supabase_admin()
    try:
        repair_sunday_pkp_statistics(sb)
        mappings = _build_mappings(sb)

        resp = sb.table('routines').select('*') \
            .eq('teacher_code', code) \
            .order('day').order('time_start').execute()

        enriched = []
        for row in (resp.data or []):
            row['course_name']  = mappings.get(row.get('course_code', ''), row.get('course_code', ''))
            row['teacher_name'] = mappings.get(row.get('teacher_code', ''), row.get('teacher_code', ''))
            enriched.append(row)

        return jsonify({'success': True, 'data': enriched})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


ROOMS = [
    {"no": "101", "label": "Room 101"},
    {"no": "201", "label": "Room 201"},
    {"no": "1001", "label": "Room 1001"},
    {"no": "Computer Lab", "label": "Computer Lab"},
]

SLOTS = [
    {"start": "09:00", "end": "10:10", "display": "9:00 – 10:10"},
    {"start": "10:15", "end": "11:25", "display": "10:15 – 11:25"},
    {"start": "11:30", "end": "12:40", "display": "11:30 – 12:40"},
    {"start": "13:35", "end": "14:45", "display": "1:35 – 2:45 PM"},
    {"start": "14:50", "end": "16:00", "display": "2:50 – 4:00 PM"},
]


def _overlaps(start_a, end_a, start_b, end_b):
    return bool(start_a and end_a and start_b and end_b) and str(start_a) < str(end_b) and str(end_a) > str(start_b)


def _cancelled_routine(row, cancellations):
    for change in cancellations:
        if change.get("course_code") != row.get("course_code"):
            continue
        if int(change.get("target_year") or 0) != int(row.get("course_year") or 0):
            continue
        if int(change.get("target_semester") or 0) != int(row.get("course_semester") or 0):
            continue
        if change.get("teacher_code") and change.get("teacher_code") != row.get("teacher_code"):
            continue
        if change.get("time_start") and (
            change.get("time_start") != row.get("time_start")
            or change.get("time_end") != row.get("time_end")
            or change.get("room_no") != row.get("room_no")
        ):
            continue
        return True
    return False


@guest_bp.route('/api/room-availability', methods=['GET'])
def get_room_availability():
    """Public, date-based room occupancy using the canonical routine + change data."""
    from datetime import datetime, date as date_cls

    raw_date = request.args.get('date', '').strip()
    raw_day = request.args.get('day', '').strip()

    if raw_date:
        try:
            selected_date = datetime.strptime(raw_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'success': False, 'error': 'Invalid date. Use YYYY-MM-DD.'}), 400
    elif raw_day in {'Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'}:
        today = date_cls.today()
        target = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].index(raw_day)
        selected_date = date_cls.fromordinal(today.toordinal() + ((target - today.weekday()) % 7))
    else:
        selected_date = date_cls.today()

    date_str = selected_date.isoformat()
    day = selected_date.strftime('%A')

    sb = get_supabase_admin()

    try:
        repair_sunday_pkp_statistics(sb)
        mappings = _build_mappings(sb)

        routines = (
            sb.table('routines')
            .select('id,day,room_no,time_start,time_end,course_code,teacher_code,program,course_year,course_semester,session')
            .eq('day', day)
            .order('room_no')
            .order('time_start')
            .execute()
            .data or []
        )

        changes = (
            sb.table('class_changes')
            .select('*')
            .eq('change_date', date_str)
            .execute()
            .data or []
        )

        cancellations = [x for x in changes if x.get('type') == 'cancel']
        extras = [x for x in changes if x.get('type') == 'extra']
        bookings = [x for x in changes if x.get('type') == 'room_booking']

        result = []
        for room in ROOMS:
            slots = []
            for slot in SLOTS:
                busy = None

                for row in routines:
                    if row.get('room_no') != room['no']:
                        continue
                    if _cancelled_routine(row, cancellations):
                        continue
                    if _overlaps(slot['start'], slot['end'], row.get('time_start'), row.get('time_end')):
                        busy = {
                            'source': 'routine',
                            'label': 'Regular Class',
                            'course_code': row.get('course_code'),
                            'course_name': mappings.get(row.get('course_code',''), row.get('course_code','')),
                            'teacher_code': row.get('teacher_code'),
                            'teacher_name': mappings.get(row.get('teacher_code',''), row.get('teacher_code','')),
                            'program': row.get('program'),
                            'year': row.get('course_year'),
                            'semester': row.get('course_semester'),
                            'session': row.get('session'),
                            'start': row.get('time_start'),
                            'end': row.get('time_end'),
                        }
                        break

                if busy is None:
                    for row in extras:
                        if row.get('room_no') != room['no']:
                            continue
                        if _overlaps(slot['start'], slot['end'], row.get('time_start'), row.get('time_end')):
                            busy = {
                                'source': 'extra',
                                'label': 'Extra Class',
                                'course_code': row.get('course_code'),
                                'course_name': mappings.get(row.get('course_code',''), row.get('course_code','')),
                                'teacher_code': row.get('teacher_code'),
                                'teacher_name': mappings.get(row.get('teacher_code',''), row.get('teacher_code','')),
                                'reason': row.get('reason') or '',
                                'start': row.get('time_start'),
                                'end': row.get('time_end'),
                            }
                            break

                if busy is None:
                    for row in bookings:
                        if row.get('room_no') != room['no']:
                            continue
                        if _overlaps(slot['start'], slot['end'], row.get('time_start'), row.get('time_end')):
                            busy = {
                                'source': 'booking',
                                'label': 'Booked',
                                'purpose': row.get('reason') or '',
                                'booked_by': row.get('created_by_name') or 'Faculty',
                                'start': row.get('time_start'),
                                'end': row.get('time_end'),
                            }
                            break

                slots.append({
                    'start': slot['start'],
                    'end': slot['end'],
                    'display': slot['display'],
                    'free': busy is None,
                    'busy': busy,
                })

            result.append({
                'room_no': room['no'],
                'label': room['label'],
                'free_count': sum(1 for x in slots if x['free']),
                'total_slots': len(slots),
                'slots': slots,
            })

        return jsonify({
            'success': True,
            'date': date_str,
            'day': day,
            'rooms': result,
            'source': {
                'routine': True,
                'cancellations': True,
                'extra_classes': True,
                'room_bookings': True,
            },
            'generated_at': datetime.utcnow().isoformat() + 'Z',
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

