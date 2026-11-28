import os
import cv2 # type: ignore
import json
import base64
import csv
import io
import sqlite3
import numpy as np # type: ignore
from datetime import datetime, date, timedelta
from flask import (  # pyright: ignore[reportMissingImports]
    Flask, render_template, request, redirect, url_for,
    session, jsonify, Response, send_file, flash
)
from werkzeug.security import (  # pyright: ignore[reportMissingImports]
    check_password_hash, generate_password_hash
)
from database import init_db, get_db_connection, DB_PATH
import capture_faces
import train_model
import recognition

app = Flask(__name__)
app.secret_key = 'super_secret_college_attendance_key_2026'

# Ensure dataset, trainer, exports directories exist
os.makedirs(os.path.join(app.root_path, 'dataset'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'trainer'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'exports'), exist_ok=True)

# Initialize Database on boot
init_db()

# Global state for camera scanner
attendance_scanner_active = False

def login_required(f):
    def decorated_function(*args, **kwargs):
        if 'admin_logged_in' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

# Context processor for global settings
@app.context_processor
def inject_global_settings():
    conn = get_db_connection()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    settings_dict = {r['key']: r['value'] for r in rows}
    return dict(settings=settings_dict)

# ----------------- AUTHENTICATION ROUTES -----------------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db_connection()
        admin = conn.execute("SELECT * FROM admin WHERE username = ?", (username,)).fetchone()
        conn.close()

        if admin and check_password_hash(admin['password_hash'], password):
            session['admin_logged_in'] = True
            session['username'] = admin['username']
            flash('Logged in successfully!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid Admin credentials!', 'danger')
            return render_template('login.html')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

# ----------------- PAGE ROUTES -----------------

@app.route('/')
@login_required
def index():
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/students')
@login_required
def students():
    conn = get_db_connection()
    dept_list = conn.execute("SELECT name FROM departments ORDER BY name ASC").fetchall()
    sem_list = conn.execute("SELECT number FROM semesters ORDER BY number ASC").fetchall()
    conn.close()
    return render_template('students.html', departments=dept_list, semesters=sem_list)

@app.route('/attendance')
@login_required
def attendance():
    conn = get_db_connection()
    students_list = conn.execute("SELECT student_id, name, department, semester, section FROM students ORDER BY student_id ASC").fetchall()
    subjects_list = conn.execute("SELECT DISTINCT subject FROM timetable").fetchall()
    conn.close()
    return render_template('attendance.html', students=students_list, subjects=subjects_list)

@app.route('/timetable')
@login_required
def timetable():
    conn = get_db_connection()
    tt_rows = conn.execute("SELECT * FROM timetable ORDER BY period_number ASC").fetchall()
    faculties = conn.execute("SELECT DISTINCT faculty FROM timetable ORDER BY faculty").fetchall()
    subjects = conn.execute("SELECT DISTINCT subject FROM timetable ORDER BY subject").fetchall()
    replacements = conn.execute('''
        SELECT * FROM class_replacements
        ORDER BY replacement_date DESC, period_number ASC
    ''').fetchall()
    conn.close()
    return render_template(
        'timetable.html',
        timetable=tt_rows,
        faculties=faculties,
        subjects=subjects,
        replacements=replacements
    )

@app.route('/calendar')
@login_required
def calendar():
    return render_template('calendar.html')

@app.route('/reports')
@login_required
def reports():
    conn = get_db_connection()
    depts = conn.execute("SELECT name FROM departments").fetchall()
    subjects = conn.execute("SELECT DISTINCT subject FROM timetable").fetchall()
    conn.close()
    return render_template('reports.html', departments=depts, subjects=subjects)

@app.route('/settings')
@login_required
def settings():
    conn = get_db_connection()
    holidays = conn.execute("SELECT * FROM holidays ORDER BY date DESC").fetchall()
    conn.close()
    return render_template('settings.html', holidays=holidays)

# ----------------- API ENDPOINTS -----------------

@app.route('/api/dashboard_metrics')
@login_required
def dashboard_metrics():
    conn = get_db_connection()
    today_str = date.today().strftime('%Y-%m-%d')

    total_students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    
    # Today's present count (distinct student_ids)
    today_present = conn.execute(
        "SELECT COUNT(DISTINCT student_id) FROM attendance WHERE date = ?", (today_str,)
    ).fetchone()[0]

    today_absent = max(0, total_students - today_present)
    attendance_pct = round((today_present / total_students * 100), 1) if total_students > 0 else 0

    # Active period
    active_p = recognition.get_active_period()
    active_p_dict = None
    if active_p:
        active_p_dict = dict(active_p)

    # Absent students today list
    absent_students = conn.execute('''
        SELECT student_id, name, department, semester, section FROM students
        WHERE student_id NOT IN (SELECT student_id FROM attendance WHERE date = ?)
    ''', (today_str,)).fetchall()
    absent_list = [dict(s) for s in absent_students]

    # Below 75% list
    # Total conducted classes count
    total_conducted = conn.execute("SELECT COUNT(DISTINCT date || '-' || period) FROM attendance").fetchone()[0] or 1
    
    low_attendance_students = []
    all_st = conn.execute("SELECT student_id, name, department FROM students").fetchall()
    for st in all_st:
        attended = conn.execute("SELECT COUNT(DISTINCT date || '-' || period) FROM attendance WHERE student_id = ?", (st['student_id'],)).fetchone()[0]
        pct = round((attended / total_conducted) * 100, 1)
        if pct < 75:
            low_attendance_students.append({
                'student_id': st['student_id'],
                'name': st['name'],
                'department': st['department'],
                'percentage': pct
            })

    conn.close()

    return jsonify({
        'total_students': total_students,
        'today_present': today_present,
        'today_absent': today_absent,
        'attendance_pct': attendance_pct,
        'active_period': active_p_dict,
        'absent_today': absent_list,
        'low_attendance': low_attendance_students,
        'current_date': datetime.now().strftime('%A, %B %d, %Y'),
        'current_time': datetime.now().strftime('%I:%M:%S %p')
    })

@app.route('/api/chart_data')
@login_required
def chart_data():
    conn = get_db_connection()
    
    # Dept wise attendance
    depts = conn.execute("SELECT name FROM departments").fetchall()
    dept_labels = [d['name'] for d in depts]
    dept_present = []
    
    today_str = date.today().strftime('%Y-%m-%d')
    for d in dept_labels:
        cnt = conn.execute('''
            SELECT COUNT(DISTINCT a.student_id) FROM attendance a
            JOIN students s ON a.student_id = s.student_id
            WHERE s.department = ? AND a.date = ?
        ''', (d, today_str)).fetchone()[0]
        dept_present.append(cnt)

    # Weekly attendance (last 7 days)
    weekly_labels = []
    weekly_present = []
    weekly_absent = []

    total_students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]

    for i in range(6, -1, -1):
        day_date = date.today() - timedelta(days=i)
        day_str = day_date.strftime('%Y-%m-%d')
        day_name = day_date.strftime('%a %d')
        weekly_labels.append(day_name)

        p_cnt = conn.execute("SELECT COUNT(DISTINCT student_id) FROM attendance WHERE date = ?", (day_str,)).fetchone()[0]
        weekly_present.append(p_cnt)
        weekly_absent.append(max(0, total_students - p_cnt))

    conn.close()

    return jsonify({
        'dept_labels': dept_labels,
        'dept_present': dept_present,
        'weekly_labels': weekly_labels,
        'weekly_present': weekly_present,
        'weekly_absent': weekly_absent
    })

# ----------------- STUDENT CRUD & CAPTURE -----------------

@app.route('/api/students/list')
@login_required
def get_students_list():
    conn = get_db_connection()
    dept = request.args.get('department')
    sem = request.args.get('semester')
    search = request.args.get('search')

    query = "SELECT * FROM students WHERE 1=1"
    params = []

    if dept:
        query += " AND department = ?"
        params.append(dept)
    if sem:
        query += " AND semester = ?"
        params.append(sem)
    if search:
        query += " AND (student_id LIKE ? OR name LIKE ? OR email LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])

    query += " ORDER BY id DESC"
    rows = conn.execute(query, params).fetchall()

    # Calculate individual attendance statistics
    total_conducted = conn.execute("SELECT COUNT(DISTINCT date || '-' || period) FROM attendance").fetchone()[0] or 1
    
    result = []
    for r in rows:
        st_dict = dict(r)
        attended = conn.execute("SELECT COUNT(DISTINCT date || '-' || period) FROM attendance WHERE student_id = ?", (st_dict['student_id'],)).fetchone()[0]
        st_dict['attended_classes'] = attended
        st_dict['total_conducted'] = total_conducted
        st_dict['missed_classes'] = max(0, total_conducted - attended)
        st_dict['attendance_pct'] = round((attended / total_conducted) * 100, 1)
        result.append(st_dict)

    conn.close()
    return jsonify(result)

@app.route('/api/students/add', methods=['POST'])
@login_required
def add_student():
    data = request.form
    student_id = data.get('student_id')
    name = data.get('name')
    department = data.get('department')
    semester = data.get('semester')
    section = data.get('section')
    phone = data.get('phone')
    email = data.get('email')

    if not student_id or not name:
        return jsonify({'success': False, 'message': 'Student ID and Name are required.'}), 400

    conn = get_db_connection()
    try:
        conn.execute('''
            INSERT INTO students (student_id, name, department, semester, section, phone, email)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (student_id, name, department, semester, section, phone, email))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Student registered successfully!'})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'success': False, 'message': f'Student ID {student_id} already exists!'}), 400

@app.route('/api/students/edit/<int:id>', methods=['POST'])
@login_required
def edit_student(id):
    data = request.form
    conn = get_db_connection()
    conn.execute('''
        UPDATE students SET name=?, department=?, semester=?, section=?, phone=?, email=?
        WHERE id=?
    ''', (data.get('name'), data.get('department'), data.get('semester'), data.get('section'), data.get('phone'), data.get('email'), id))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Student details updated successfully!'})

@app.route('/api/students/delete/<int:id>', methods=['POST'])
@login_required
def delete_student(id):
    conn = get_db_connection()
    student = conn.execute("SELECT student_id FROM students WHERE id=?", (id,)).fetchone()
    if student:
        st_id = student['student_id']
        conn.execute("DELETE FROM students WHERE id=?", (id,))
        conn.execute("DELETE FROM attendance WHERE student_id=?", (st_id,))
        conn.commit()
        
        # Remove face images folder
        student_dir = os.path.join(app.root_path, 'dataset', str(st_id))
        if os.path.exists(student_dir):
            import shutil
            shutil.rmtree(student_dir)
            
    conn.close()
    return jsonify({'success': True, 'message': 'Student and related records deleted successfully!'})

@app.route('/api/students/capture_frame', methods=['POST'])
@login_required
def capture_frame():
    student_id = request.form.get('student_id')
    count = request.form.get('count')
    img_data = request.form.get('image') # Base64 string

    if not student_id or not img_data or not count:
        return jsonify({'success': False, 'message': 'Invalid parameters.'}), 400

    # Decode base64
    try:
        header, encoded = img_data.split(",", 1)
        image_bytes = base64.b64decode(encoded)
        success = capture_faces.save_base64_face(student_id, image_bytes, count)
        if success:
            # Update DB face_enrolled count if reaching 20
            if int(count) >= 20:
                conn = get_db_connection()
                conn.execute("UPDATE students SET face_enrolled = 1 WHERE student_id = ?", (student_id,))
                conn.commit()
                conn.close()
            return jsonify({'success': True, 'message': f'Photo {count}/20 captured!'})
        else:
            return jsonify({'success': False, 'message': 'No face detected in frame. Adjust position.'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/train_model', methods=['POST'])
@login_required
def train_model_api():
    success, msg = train_model.train_recognizer()
    if success:
        return jsonify({'success': True, 'message': msg})
    else:
        return jsonify({'success': False, 'message': msg}), 400

# ----------------- TIMETABLE API -----------------

@app.route('/api/timetable/add', methods=['POST'])
@login_required
def add_timetable_entry():
    d = request.form
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO timetable (day_of_week, period_number, start_time, end_time, subject, faculty, room_number)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (d.get('day_of_week'), d.get('period_number'), d.get('start_time'), d.get('end_time'), d.get('subject'), d.get('faculty'), d.get('room_number')))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Timetable entry added successfully!'})

@app.route('/api/timetable/delete/<int:id>', methods=['POST'])
@login_required
def delete_timetable_entry(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM timetable WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Timetable entry deleted!'})

@app.route('/api/class-replacements/add', methods=['POST'])
@login_required
def add_class_replacement():
    replacement_date = request.form.get('replacement_date', '').strip()
    period_value = request.form.get('period_number', '').strip()
    faculty = request.form.get('faculty', '').strip()
    subject = request.form.get('subject', '').strip()

    try:
        parsed_date = datetime.strptime(replacement_date, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'success': False, 'message': 'Select a valid replacement date.'}), 400

    try:
        period_number = int(period_value)
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Select a valid period.'}), 400

    if not 1 <= period_number <= 6 or not faculty or not subject:
        return jsonify({
            'success': False,
            'message': 'Select a period, replacement staff, and subject.'
        }), 400

    conn = get_db_connection()
    scheduled_period = conn.execute('''
        SELECT id FROM timetable
        WHERE day_of_week = ? AND period_number = ?
        LIMIT 1
    ''', (parsed_date.strftime('%A'), period_number)).fetchone()
    if not scheduled_period:
        conn.close()
        return jsonify({
            'success': False,
            'message': 'There is no scheduled class for that date and period.'
        }), 400

    conn.execute('''
        INSERT INTO class_replacements (replacement_date, period_number, subject, faculty)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(replacement_date, period_number) DO UPDATE SET
            subject = excluded.subject,
            faculty = excluded.faculty
    ''', (replacement_date, period_number, subject, faculty))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Class replacement saved successfully.'})

@app.route('/api/class-replacements/delete/<int:id>', methods=['POST'])
@login_required
def delete_class_replacement(id):
    conn = get_db_connection()
    result = conn.execute("DELETE FROM class_replacements WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        return jsonify({'success': False, 'message': 'Class replacement not found.'}), 404
    return jsonify({'success': True, 'message': 'Class replacement removed.'})

# ----------------- ATTENDANCE SCANNER & LOGS API -----------------

@app.route('/api/start_attendance', methods=['POST'])
@login_required
def start_attendance():
    global attendance_scanner_active
    attendance_scanner_active = True
    active_p = recognition.get_active_period()
    p_info = dict(active_p) if active_p else None
    return jsonify({'success': True, 'message': 'Attendance Scanner Started!', 'active_period': p_info})

@app.route('/api/stop_attendance', methods=['POST'])
@login_required
def stop_attendance():
    global attendance_scanner_active
    attendance_scanner_active = False
    return jsonify({'success': True, 'message': 'Attendance Scanner Stopped!'})

@app.route('/api/process_webcam_frame', methods=['POST'])
@login_required
def process_webcam_frame():
    global attendance_scanner_active
    req_json = request.get_json(silent=True) or {}
    img_data = req_json.get('image')
    if not img_data:
        return jsonify({'success': False, 'message': 'Missing image frame.'}), 400

    try:
        if ',' in img_data:
            _, encoded = img_data.split(",", 1)
        else:
            encoded = img_data
        image_bytes = base64.b64decode(encoded)
        nparr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if frame is None:
            return jsonify({'success': False, 'message': 'Image frame could not be decoded.'}), 400

        recognizer, label_map = recognition.load_model()
        active_p = recognition.get_active_period()

        _, results = recognition.recognize_faces_in_frame(frame, recognizer, label_map, active_p if attendance_scanner_active else None)
        
        return jsonify({'success': True, 'results': results, 'active_period': dict(active_p) if active_p else None})
    except Exception as e:
        print("Error in process_webcam_frame:", e)
        return jsonify({'success': False, 'results': [], 'message': str(e)}), 500

@app.route('/api/attendance/logs')
@login_required
def get_attendance_logs():
    conn = get_db_connection()
    date_val = request.args.get('date', date.today().strftime('%Y-%m-%d'))
    dept = request.args.get('department')
    subject = request.args.get('subject')

    query = '''
        SELECT a.*, s.department, s.semester, s.section 
        FROM attendance a
        JOIN students s ON a.student_id = s.student_id
        WHERE a.date = ?
    '''
    params = [date_val]

    if dept:
        query += " AND s.department = ?"
        params.append(dept)
    if subject:
        query += " AND a.subject = ?"
        params.append(subject)

    query += " ORDER BY a.id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()

    return jsonify([dict(r) for r in rows])

@app.route('/api/mark_manual_attendance', methods=['POST'])
@login_required
def mark_manual_attendance():
    d = request.form
    student_id = d.get('student_id')
    att_date = d.get('date', date.today().strftime('%Y-%m-%d'))
    subject = d.get('subject')
    status = d.get('status', 'Present')

    conn = get_db_connection()
    student = conn.execute("SELECT name FROM students WHERE student_id = ?", (student_id,)).fetchone()
    if not student:
        conn.close()
        return jsonify({'success': False, 'message': 'Student not found!'}), 400

    conn.execute('''
        INSERT INTO attendance (student_id, name, date, time, subject, faculty, period, status)
        VALUES (?, ?, ?, ?, ?, 'Manual Admin Override', 1, ?)
    ''', (student_id, student['name'], att_date, datetime.now().strftime('%H:%M:%S'), subject or 'Manual', status))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': f'Attendance marked manually for {student["name"]}.'})

# ----------------- CALENDAR API -----------------

@app.route('/api/calendar_events')
@login_required
def calendar_events():
    conn = get_db_connection()
    
    # Get distinct attendance dates
    att_dates = conn.execute("SELECT date, COUNT(DISTINCT student_id) as count FROM attendance GROUP BY date").fetchall()
    holidays = conn.execute("SELECT date, description FROM holidays").fetchall()
    conn.close()

    events = []

    for row in att_dates:
        events.append({
            'title': f'Present: {row["count"]} Students',
            'start': row['date'],
            'color': '#10b981', # Green
            'type': 'attendance'
        })

    for h in holidays:
        events.append({
            'title': f'Holiday: {h["description"]}',
            'start': h['date'],
            'color': '#3b82f6', # Blue
            'type': 'holiday'
        })

    return jsonify(events)

# ----------------- REPORTS & EXPORTS API -----------------

@app.route('/api/reports/data')
@login_required
def reports_data():
    conn = get_db_connection()
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    dept = request.args.get('department')
    subject = request.args.get('subject')

    query = '''
        SELECT a.*, s.department, s.semester, s.section
        FROM attendance a
        JOIN students s ON a.student_id = s.student_id
        WHERE 1=1
    '''
    params = []

    if start_date:
        query += " AND a.date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND a.date <= ?"
        params.append(end_date)
    if dept:
        query += " AND s.department = ?"
        params.append(dept)
    if subject:
        query += " AND a.subject = ?"
        params.append(subject)

    query += " ORDER BY a.date DESC, a.time DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()

    return jsonify([dict(r) for r in rows])

@app.route('/api/export/<format_type>')
@login_required
def export_reports(format_type):
    conn = get_db_connection()
    rows = conn.execute('''
        SELECT a.date, a.time, a.student_id, a.name, s.department, s.semester, s.section, a.subject, a.faculty, a.period, a.status
        FROM attendance a
        JOIN students s ON a.student_id = s.student_id
        ORDER BY a.date DESC, a.time DESC
    ''').fetchall()
    conn.close()

    if format_type == 'csv' or format_type == 'excel':
        si = io.StringIO()
        cw = csv.writer(si)
        cw.writerow(['Date', 'Time', 'Student ID', 'Student Name', 'Department', 'Semester', 'Section', 'Subject', 'Faculty', 'Period', 'Status'])
        for r in rows:
            cw.writerow([r['date'], r['time'], r['student_id'], r['name'], r['department'], r['semester'], r['section'], r['subject'], r['faculty'], r['period'], r['status']])
        
        output = io.BytesIO()
        output.write(si.getvalue().encode('utf-8'))
        output.seek(0)
        
        ext = 'csv' if format_type == 'csv' else 'xls'
        mimetype = 'text/csv' if format_type == 'csv' else 'application/vnd.ms-excel'
        return send_file(output, mimetype=mimetype, as_attachment=True, download_name=f'attendance_report.{ext}')

    elif format_type == 'pdf':
        # Render a print-friendly HTML page that opens printer dialog
        return render_template('reports_print.html', records=rows, print_date=datetime.now().strftime('%Y-%m-%d %H:%M'))

    return jsonify({'error': 'Invalid format'}), 400

# ----------------- SETTINGS & BACKUP/RESTORE API -----------------

@app.route('/api/settings/update', methods=['POST'])
@login_required
def update_settings():
    form_data = request.form
    conn = get_db_connection()
    for key in ['college_name', 'semester_start', 'semester_end', 'required_attendance_pct', 'default_camera', 'theme']:
        if key in form_data:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, form_data.get(key)))
    
    # Handle password change
    old_pass = form_data.get('old_password')
    new_pass = form_data.get('new_password')
    if old_pass and new_pass:
        admin = conn.execute("SELECT * FROM admin WHERE username=?", (session['username'],)).fetchone()
        if admin and check_password_hash(admin['password_hash'], old_pass):
            conn.execute("UPDATE admin SET password_hash=? WHERE username=?", (generate_password_hash(new_pass), session['username']))
            flash('Password updated successfully!', 'success')
        else:
            flash('Old password incorrect!', 'danger')

    conn.commit()
    conn.close()
    flash('Settings updated successfully!', 'success')
    return redirect(url_for('settings'))

@app.route('/api/holidays/add', methods=['POST'])
@login_required
def add_holiday():
    h_date = request.form.get('date')
    desc = request.form.get('description')
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO holidays (date, description) VALUES (?, ?)", (h_date, desc))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Holiday added successfully!'})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'success': False, 'message': 'Holiday already exists for this date.'}), 400

@app.route('/api/holidays/delete/<int:id>', methods=['POST'])
@login_required
def delete_holiday(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM holidays WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Holiday deleted!'})

@app.route('/api/backup_db')
@login_required
def backup_db():
    if os.path.exists(DB_PATH):
        return send_file(DB_PATH, as_attachment=True, download_name=f'database_backup_{datetime.now().strftime("%Y%m%d")}.db')
    return jsonify({'error': 'Database file not found'}), 404

@app.route('/api/restore_db', methods=['POST'])
@login_required
def restore_db():
    if 'db_file' not in request.files:
        flash('No file selected for restore.', 'danger')
        return redirect(url_for('settings'))
    file = request.files['db_file']
    if file.filename.endswith('.db'):
        file.save(DB_PATH)
        init_db()
        flash('Database restored successfully!', 'success')
    else:
        flash('Invalid database file format.', 'danger')
    return redirect(url_for('settings'))

if __name__ == '__main__':
    print("==========================================================")
    print(" Starting AI Attendance System on http://127.0.0.1:5000")
    print(" Default Admin: admin | Password: admin123")
    print("==========================================================")
    app.run(host='127.0.0.1', port=5000, debug=True)
