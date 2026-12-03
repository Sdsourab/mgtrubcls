"""
core/excel_parser.py
════════════════════
Routine seed data + file parsers.

Supports:
  • get_seed_routines()   — hardcoded data (22 November 2026 final routine)
  • get_seed_mappings()   — teachers + course name mappings
  • parse_routine_excel() — parse .xlsx files (flat table format)
  • parse_routine_word()  — parse .docx files in official RUB format:
                            Day | Room No. | 9.00-10.10 | 10.15-11.25 |
                            11.30-12.40 | 12.40-1.35 (Prayer) | 1.35-2.45 | 2.50-4.00
                            Cell format: TEACHER_CODE (COURSE_CODE)
                            e.g.  PKP (MGT-3102)

Effective from: 22 November 2026
"""
import re
from typing import List, Dict

# ── Routine effective date ────────────────────────────────────
ROUTINE_UPDATED_DATE = "22 November 2026"

# ── Course → (program, year, semester) ───────────────────────
COURSE_META: Dict[str, tuple] = {
    # Exact batch mapping for the 22 November 2026 final routine.
    'MGT-1101': ('BBA', 1, 1, '2025-26'), 'MGT-1102': ('BBA', 1, 1, '2025-26'),
    'MGT-1103': ('BBA', 1, 1, '2025-26'), 'MGT-1104': ('BBA', 1, 1, '2025-26'), 'MGT-1105': ('BBA', 1, 1, '2025-26'),
    'GED-1202': ('BBA', 1, 1, '2025-26'),

    'MGT-2101': ('BBA', 2, 1, '2024-25'), 'MGT-2102': ('BBA', 2, 1, '2024-25'),
    'GED-2102': ('BBA', 2, 1, '2024-25'), 'GED-2103': ('BBA', 2, 1, '2024-25'),
    'GED-2104': ('BBA', 2, 1, '2024-25'), 'MGT-2105': ('BBA', 2, 1, '2024-25'),

    'MGT-3101': ('BBA', 3, 1, '2023-24'), 'MGT-3102': ('BBA', 3, 1, '2023-24'),
    'MGT-3103': ('BBA', 3, 1, '2023-24'), 'MGT-3104': ('BBA', 3, 1, '2023-24'), 'MGT-3105': ('BBA', 3, 1, '2023-24'),

    'MGT-4101': ('BBA', 4, 1, '2022-23'), 'MGT-4102': ('BBA', 4, 1, '2022-23'),
    'MGT-4103': ('BBA', 4, 1, '2022-23'), 'MGT-4104': ('BBA', 4, 1, '2022-23'), 'MGT-4105': ('BBA', 4, 1, '2022-23'),

    'MGT-4201': ('BBA', 4, 2, '2021-22'), 'MGT-4202': ('BBA', 4, 2, '2021-22'),
    'MGT-4203': ('BBA', 4, 2, '2021-22'), 'MGT-4204': ('BBA', 4, 2, '2021-22'), 'MGT-4205': ('BBA', 4, 2, '2021-22'),

    'HRM-5102': ('MBA', 1, 1, ''),  # Code is present in the routine; its name/session is not listed in the image.
    'HRM-5201': ('MBA', 2, 2, '2024-25'), 'HRM-5202': ('MBA', 2, 2, '2024-25'),
    'HRM-5203': ('MBA', 2, 2, '2024-25'), 'HRM-5204': ('MBA', 2, 2, '2024-25'), 'HRM-5205': ('MBA', 2, 2, '2024-25'),
}

# ── Valid days ─────────────────────────────────────────────────
VALID_DAYS = {'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday',
              'Friday', 'Saturday'}

# ── Official display format for time_slot field ───────────────
_SLOT_DISPLAY: Dict[tuple, str] = {
    ('09:00', '10:10'): '9.00-10.10',
    ('10:15', '11:25'): '10.15-11.25',
    ('11:30', '12:40'): '11.30-12.40',
    ('13:35', '14:45'): '1.35-2.45',
    ('14:50', '16:00'): '2.50-4.00',
}

# ── Time slot column header → (time_start, time_end) ─────────
SLOT_MAP: Dict[str, tuple] = {
    '9.00-10.10':   ('09:00', '10:10'),
    '9:00-10:10':   ('09:00', '10:10'),
    '09:00-10:10':  ('09:00', '10:10'),
    '10.15-11.25':  ('10:15', '11:25'),
    '10:15-11:25':  ('10:15', '11:25'),
    '11.30-12.40':  ('11:30', '12:40'),
    '11:30-12.40':  ('11:30', '12:40'),
    '11:30-12:40':  ('11:30', '12:40'),
    '1.35-2.45':    ('13:35', '14:45'),
    '1:35-2:45':    ('13:35', '14:45'),
    '13:35-14:45':  ('13:35', '14:45'),
    '2.50-4.00':    ('14:50', '16:00'),
    '2:50-4:00':    ('14:50', '16:00'),
    '14:50-16:00':  ('14:50', '16:00'),
}

# Columns to SKIP (Prayer & Lunch etc.)
SKIP_SLOT_KEYWORDS = {'prayer', 'lunch', 'break', '12.40-1.35', '12:40-1:35', '12.40–1.35', '12:40–1:35'}

# Cell content pattern: TEACHER_CODE (COURSE_CODE)
_CELL_PATTERN = re.compile(
    r'([A-Z]{2,6})\s*\(([A-Z]{2,6}-\d{3,4}[A-Z]?)\)',
    re.IGNORECASE
)


def _resolve_slot(raw_header: str):
    """Return (time_start, time_end) for a column header, or None to skip."""
    cleaned = raw_header.strip().replace('\n', ' ').strip()
    low = cleaned.lower()
    for kw in SKIP_SLOT_KEYWORDS:
        if kw in low:
            return None
    for key, val in SLOT_MAP.items():
        if key.lower() in low or low in key.lower():
            return val
    times = re.findall(r'(\d{1,2})[.:](\d{2})', cleaned)
    if len(times) >= 2:
        h1, m1 = int(times[0][0]), int(times[0][1])
        h2, m2 = int(times[1][0]), int(times[1][1])
        if h1 < 7:
            h1 += 12
        if h2 < h1:
            h2 += 12
        return (f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}")
    return None


def _parse_cell(text: str):
    """Parse 'PKP (MGT-3102)' → ('PKP', 'MGT-3102') or None."""
    text = text.strip().replace('\n', ' ')
    if not text:
        return None
    m = _CELL_PATTERN.search(text)
    if m:
        return m.group(1).upper(), m.group(2).upper()
    return None


def _build_entry(day: str, room: str, time_start: str, time_end: str,
                 teacher_code: str, course_code: str,
                 session: str | None = None) -> Dict:
    meta = COURSE_META.get(course_code.upper(), ('ALL', 0, 0, ''))
    time_slot = _SLOT_DISPLAY.get((time_start, time_end),
                                   f"{time_start}-{time_end}")
    return {
        'day':             day,
        'room_no':         room,
        'time_slot':       time_slot,
        'time_start':      time_start,
        'time_end':        time_end,
        'course_code':     course_code.upper(),
        'teacher_code':    teacher_code.upper(),
        'program':         meta[0],
        'course_year':     meta[1],
        'course_semester': meta[2],
        # Known final-routine courses use their canonical session.
        # Unknown course codes keep session as NULL instead of inheriting
        # an old default.
        'session':         meta[3] or session or None,
        'effective_from':  '2026-11-22',
    }


# ══════════════════════════════════════════════════════════════
# WORD (.docx) PARSER — official RUB routine format
# ══════════════════════════════════════════════════════════════

def parse_routine_word(file_path: str) -> List[Dict]:
    """
    Parse the official Rabindra University Word routine table.

    Expected Word table columns:
      Day | Room No. | 9.00-10.10 | 10.15-11.25 | 11.30-12.40 |
      12.40-1.35 (Prayer) | 1.35-2.45 | 2.50-4.00

    Cell content: TEACHER_CODE (COURSE_CODE)  e.g. PKP (MGT-3102)
    """
    try:
        from docx import Document
    except ImportError:
        raise ImportError("python-docx not installed. Run: pip install python-docx")

    doc = Document(file_path)
    if not doc.tables:
        raise ValueError("No tables found in Word document.")

    entries: List[Dict] = []

    for table in doc.tables:
        rows = table.rows
        if len(rows) < 2:
            continue

        header_cells = [cell.text for cell in rows[0].cells]
        col_slots: Dict[int, tuple] = {}
        day_col  = None
        room_col = None

        for i, hdr in enumerate(header_cells):
            low = hdr.strip().lower()
            if low in ('day', 'days', ''):
                day_col = i
                col_slots[i] = None
            elif low in ('room', 'room no', 'room no.', 'room number', 'room_no'):
                room_col = i
                col_slots[i] = None
            else:
                col_slots[i] = _resolve_slot(hdr)

        if day_col is None:
            day_col = 0
        if room_col is None:
            room_col = 1

        current_day = ''
        for row in rows[1:]:
            cells = row.cells
            raw_day = cells[day_col].text.strip() if day_col < len(cells) else ''
            if raw_day:
                candidate = raw_day.strip().title()
                if candidate in VALID_DAYS:
                    current_day = candidate
            if not current_day:
                continue

            room = cells[room_col].text.strip() if room_col < len(cells) else ''
            if not room:
                continue

            for col_idx, slot in col_slots.items():
                if slot is None:
                    continue
                if col_idx >= len(cells):
                    continue
                parsed = _parse_cell(cells[col_idx].text)
                if parsed is None:
                    continue
                teacher_code, course_code = parsed
                time_start, time_end = slot
                entries.append(_build_entry(
                    day=current_day, room=room,
                    time_start=time_start, time_end=time_end,
                    teacher_code=teacher_code, course_code=course_code,
                ))

    if not entries:
        raise ValueError(
            "No valid routine entries found. Make sure the Word file uses "
            "the official RUB format: Day | Room No. | time slots, "
            "with cells like 'PKP (MGT-3102)'."
        )

    seen: set = set()
    unique: List[Dict] = []
    for e in entries:
        key = (e['day'], e['room_no'], e['time_start'], e['course_code'])
        if key not in seen:
            seen.add(key)
            unique.append(e)
    return unique


# ══════════════════════════════════════════════════════════════
# EXCEL (.xlsx) PARSER — flat table format (legacy)
# ══════════════════════════════════════════════════════════════

def parse_routine_excel(file_path: str) -> List[Dict]:
    """
    Parse a flat .xlsx routine file.
    Required columns: day, room_no, time_start, time_end,
                      course_code, teacher_code
    """
    if file_path.lower().endswith('.docx'):
        return parse_routine_word(file_path)

    import pandas as pd
    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        raise ValueError(f"Could not read Excel file: {e}")

    required = {'day', 'room_no', 'time_start', 'time_end', 'course_code', 'teacher_code'}
    cols = {c.strip().lower() for c in df.columns}
    if not required.issubset(cols):
        raise ValueError(f"Missing columns: {required - cols}")

    df.columns = [c.strip().lower() for c in df.columns]
    entries: List[Dict] = []

    for _, row in df.iterrows():
        try:
            def norm(t: str) -> str:
                p = str(t).strip().split(':')
                return f"{p[0].zfill(2)}:{p[1].zfill(2)}" if len(p) == 2 else str(t)

            raw_session = row.get('session', '')
            session = '' if str(raw_session).lower() == 'nan' else str(raw_session).strip()
            session = session or None

            entry = _build_entry(
                day          = str(row.get('day', '')).strip(),
                room         = str(row.get('room_no', '')).strip(),
                time_start   = norm(str(row.get('time_start', ''))),
                time_end     = norm(str(row.get('time_end', ''))),
                teacher_code = str(row.get('teacher_code', '')).strip().upper(),
                course_code  = str(row.get('course_code', '')).strip().upper(),
                session      = session,
            )
            if entry['day'] and entry['course_code']:
                entries.append(entry)
        except Exception:
            continue
    return entries


# ══════════════════════════════════════════════════════════════
# FINAL SEED DATA — official routine effective 22 November 2026
# Dept. of Management, Rabindra University, Bangladesh
# Total: 55 class entries across 3 rooms + Computer Lab, 5 days
# ══════════════════════════════════════════════════════════════

def get_seed_routines() -> List[Dict]:
    """Exact 22 November 2026 routine from the supplied final image."""
    data = [
        ("Sunday","101","09:00","10:10","KHR","MGT-4105"),("Sunday","101","10:15","11:25","AH","MGT-4104"),("Sunday","101","11:30","12:40","THT","MGT-4103"),("Sunday","101","13:35","14:45","THT","MGT-4204"),("Sunday","101","14:50","16:00","MK","MGT-4202"),
        ("Sunday","201","09:00","10:10","PKP","MGT-2102"),("Sunday","201","10:15","11:25","KHR","GED-2103"),("Sunday","201","11:30","12:40","AH","GED-2104"),("Sunday","201","13:35","14:45","MK","MGT-3102"),("Sunday","201","14:50","16:00","HR","MGT-3104"),
        ("Sunday","1001","10:15","11:25","THT","MGT-1103"),("Sunday","1001","11:30","12:40","MK","MGT-1102"),
        ("Monday","101","09:00","10:10","HR","MGT-4203"),("Monday","101","10:15","11:25","PKP","MGT-4201"),("Monday","101","11:30","12:40","KHR","MGT-4205"),("Monday","101","13:35","14:45","KHR","HRM-5102"),("Monday","101","14:50","16:00","KHR","HRM-5102"),
        ("Monday","201","09:00","10:10","PKP","MGT-4101"),("Monday","201","10:15","11:25","HR","MGT-4102"),("Monday","201","11:30","12:40","AH","MGT-4104"),("Monday","201","13:35","14:45","AH","GED-2104"),("Monday","201","14:50","16:00","THT","MGT-2105"),
        ("Tuesday","101","09:00","10:10","PKP","GED-2102"),("Tuesday","101","10:15","11:25","KHR","GED-2103"),("Tuesday","101","11:30","12:40","HR","MGT-2101"),("Tuesday","101","13:35","14:45","HR","MGT-4102"),("Tuesday","101","14:50","16:00","PKP","MGT-4101"),
        ("Tuesday","201","09:00","10:10","THT","MGT-3101"),("Tuesday","201","10:15","11:25","MK","MGT-3102"),("Tuesday","201","11:30","12:40","KHR","MGT-3103"),("Tuesday","201","13:35","14:45","AH","HRM-5205"),("Tuesday","201","14:50","16:00","THT","MGT-1103"),("Tuesday","1001","11:30","12:40","AH","MGT-1105"),
        ("Wednesday","101","09:00","10:10","AH","MGT-3105"),("Wednesday","101","10:15","11:25","KHR","MGT-3103"),("Wednesday","101","11:30","12:40","HR","MGT-3104"),("Wednesday","101","13:35","14:45","HR","MGT-2101"),("Wednesday","101","14:50","16:00","AH","HRM-5205"),
        ("Wednesday","201","09:00","10:10","THT","MGT-4204"),("Wednesday","201","10:15","11:25","PKP","MGT-4201"),("Wednesday","201","11:30","12:40","THT","MGT-2105"),("Wednesday","201","13:35","14:45","AH","MGT-1105"),("Wednesday","201","14:50","16:00","MK","MGT-1102"),
        ("Thursday","101","09:00","10:10","HR","MGT-4203"),("Thursday","101","10:15","11:25","KHR","MGT-4205"),("Thursday","101","11:30","12:40","MK","MGT-4202"),("Thursday","101","13:35","14:45","THT","MGT-4103"),("Thursday","101","14:50","16:00","KHR","MGT-4105"),
        ("Thursday","201","09:00","10:10","AH","MGT-3105"),("Thursday","201","10:15","11:25","HR","MGT-3104"),("Thursday","201","11:30","12:40","THT","MGT-3101"),("Thursday","201","13:35","14:45","MK","HRM-5201"),("Thursday","201","14:50","16:00","MK","HRM-5201"),
        ("Monday","Computer Lab","11:30","12:40","TI","GED-1202"),("Wednesday","Computer Lab","11:30","12:40","TI","GED-1202"),
    ]
    return [_build_entry(*row) for row in data]

def get_seed_mappings() -> List[Dict]:
    """Only mappings supported by the 22 November 2026 final routine image."""
    data = [
        # Teachers — exact names shown under the routine.
        ("HR", "Habibur Rahaman", "teacher"),
        ("MK", "Malina Khatun", "teacher"),
        ("PKP", "Proshanta Kumar Podder", "teacher"),
        ("TI", "Md. Tarequl Islam", "teacher"),
        ("AH", "Alamgir Hossain", "teacher"),
        ("KHR", "Md. Kazi Hafizur Rahman", "teacher"),
        ("THT", "Tamima Hasan Taishi", "teacher"),

        # BBA 1st Year 1st Semester — Session 2025-26
        ("MGT-1101", "Principles of Management", "course"),
        ("MGT-1102", "Introduction to Business", "course"),
        ("MGT-1103", "Principles and Practices of Accounting", "course"),
        ("MGT-1104", "Principles of Marketing", "course"),
        ("MGT-1105", "History of Liberation War and Emergence of Bangladesh", "course"),

        # BBA 2nd Year 1st Semester — Session 2024-25
        ("MGT-2101", "Organization Behavior", "course"),
        ("GED-2102", "Statistics-I", "course"),
        ("GED-2103", "Commercial Law", "course"),
        ("GED-2104", "Macroeconomics", "course"),
        ("MGT-2105", "Financial Management", "course"),

        # BBA 3rd Year 1st Semester — Session 2023-24
        ("MGT-3101", "Bank Management", "course"),
        ("MGT-3102", "Industrial Law", "course"),
        ("MGT-3103", "Insurance and Risk Management", "course"),
        ("MGT-3104", "Taxation and Auditing", "course"),
        ("MGT-3105", "Innovation and Change Management", "course"),

        # BBA 4th Year 1st Semester — Session 2022-23
        ("MGT-4101", "International Business", "course"),
        ("MGT-4102", "E-Business", "course"),
        ("MGT-4103", "Cost and Management Accounting", "course"),
        ("MGT-4104", "Supply Chain Management", "course"),
        ("MGT-4105", "Operations Management", "course"),

        # BBA 4th Year 2nd Semester — Session 2021-22
        ("MGT-4201", "Management Thoughts", "course"),
        ("MGT-4202", "Strategic Management", "course"),
        ("MGT-4203", "Total Quality Management", "course"),
        ("MGT-4204", "Project Management", "course"),
        ("MGT-4205", "Research Methodology", "course"),

        # MBA 2nd Year 2nd Semester — Session 2024-25
        ("HRM-5201", "International Human Resource Management", "course"),
        ("HRM-5202", "Human Resource Information System", "course"),
        ("HRM-5203", "Career Planning and Development", "course"),
        ("HRM-5204", "Performance Management", "course"),
        ("HRM-5205", "Contemporary Issues in HRM", "course"),

        # These codes are present in the final routine but not named in the
        # supplied course-name list. Keep the code as the display name rather
        # than inventing a course title; the routine still needs the mapping
        # row because routines.course_code has a foreign-key constraint.
        ("MGT-2102", "MGT-2102", "course"),
        ("GED-1202", "GED-1202", "course"),
        ("HRM-5102", "HRM-5102", "course"),
    ]
    return [{"code": code, "full_name": name, "type": kind} for code, name, kind in data]
