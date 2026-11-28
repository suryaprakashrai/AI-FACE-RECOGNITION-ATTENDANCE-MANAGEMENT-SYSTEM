import cv2
import os
import json
import numpy as np
import uuid
from datetime import datetime
from database import get_db_connection
from face_processing import detect_faces, prepare_face_roi

TRAINER_FILE = os.path.join(os.path.dirname(__file__), 'trainer', 'trainer.yml')
LABELS_FILE = os.path.join(os.path.dirname(__file__), 'trainer', 'labels.json')

LBPH_DISTANCE_THRESHOLD = 60.0
SAVE_REJECTED_FACES = os.environ.get("SAVE_REJECTED_FACES") == "1"
REJECTED_FACE_DIR = os.path.join(os.path.dirname(__file__), "debug_faces")
_cached_model = None
_cached_model_mtimes = None

def load_model():
    global _cached_model, _cached_model_mtimes

    if not hasattr(cv2, 'face') or not hasattr(cv2.face, 'LBPHFaceRecognizer_create'):
        raise RuntimeError(
            "OpenCV face module is unavailable. Install opencv-contrib-python."
        )
    if not os.path.exists(TRAINER_FILE) or not os.path.exists(LABELS_FILE):
        raise FileNotFoundError(
            "Trained face model is missing. Capture face samples and train the model."
        )

    mtimes = (os.path.getmtime(TRAINER_FILE), os.path.getmtime(LABELS_FILE))
    if _cached_model is not None and mtimes == _cached_model_mtimes:
        return _cached_model

    recognizer = cv2.face.LBPHFaceRecognizer_create(
        radius=1, neighbors=8, grid_x=8, grid_y=8
    )
    recognizer.read(TRAINER_FILE)
    with open(LABELS_FILE, 'r') as f:
        raw_map = json.load(f)
    _cached_model = (recognizer, {int(k): v for k, v in raw_map.items()})
    _cached_model_mtimes = mtimes
    return _cached_model

def get_active_period(now=None):
    """Find the active timetable period, applying any date-specific replacement."""
    now = now or datetime.now()
    day_name = now.strftime('%A') # e.g. Monday
    current_time_str = now.strftime('%H:%M')
    current_date = now.strftime('%Y-%m-%d')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM timetable
        WHERE day_of_week = ? AND start_time <= ? AND end_time >= ?
        ORDER BY period_number ASC LIMIT 1
    ''', (day_name, current_time_str, current_time_str))
    row = cursor.fetchone()
    if row:
        period = dict(row)
        replacement = conn.execute('''
            SELECT subject, faculty FROM class_replacements
            WHERE replacement_date = ? AND period_number = ?
        ''', (current_date, period['period_number'])).fetchone()
        if replacement:
            period['scheduled_subject'] = period['subject']
            period['scheduled_faculty'] = period['faculty']
            period['subject'] = replacement['subject']
            period['faculty'] = replacement['faculty']
            period['is_replacement'] = True
        else:
            period['is_replacement'] = False
    else:
        period = None
    conn.close()
    return period

def mark_attendance_in_db(student_id, active_period):
    """Marks attendance in SQLite database if not already marked for this student & period today."""
    if not active_period:
        return False, "No active class period right now."

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get student info
    cursor.execute("SELECT name FROM students WHERE student_id = ?", (student_id,))
    student = cursor.fetchone()
    if not student:
        conn.close()
        return False, "Student not found in database."

    student_name = student['name']
    today_date = datetime.now().strftime('%Y-%m-%d')
    current_time = datetime.now().strftime('%H:%M:%S')

    period_num = active_period['period_number']
    subject = active_period['subject']
    faculty = active_period['faculty']

    # Check if already marked today for this period
    cursor.execute('''
        SELECT id FROM attendance
        WHERE student_id = ? AND date = ? AND period = ?
    ''', (student_id, today_date, period_num))

    existing = cursor.fetchone()
    if existing:
        conn.close()
        return False, f"Attendance already marked for {student_name} in Period {period_num}."

    # Insert attendance
    cursor.execute('''
        INSERT INTO attendance (student_id, name, date, time, subject, faculty, period, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Present')
    ''', (student_id, student_name, today_date, current_time, subject, faculty, period_num))

    conn.commit()
    conn.close()
    return True, f"Attendance marked for {student_name} ({subject} - Period {period_num})!"


def save_rejected_face(face_roi):
    if not SAVE_REJECTED_FACES:
        return
    os.makedirs(REJECTED_FACE_DIR, exist_ok=True)
    filename = f"{datetime.now():%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:8]}.jpg"
    path = os.path.join(REJECTED_FACE_DIR, filename)
    if not cv2.imwrite(path, face_roi):
        raise OSError(f"Could not save rejected face crop: {path}")


def recognize_faces_in_frame(frame, recognizer, label_map, active_period=None):
    """Processes a frame, detects faces, predicts student ID, draws overlay, and auto-marks attendance."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detect_faces(gray)

    results = []

    for (x, y, w, h) in faces:
        face_roi = gray[y:y+h, x:x+w]
        face_roi_resized = prepare_face_roi(face_roi)

        student_id = "Unknown"
        student_name = "Unknown"
        distance = None
        attendance_marked = False
        message = "Unknown Face"

        if recognizer is not None and len(label_map) > 0:
            label, dist = recognizer.predict(face_roi_resized)

            if dist <= LBPH_DISTANCE_THRESHOLD:
                student_id = label_map.get(label, "Unknown")
                if student_id != "Unknown":
                    # Get name from DB
                    conn = get_db_connection()
                    row = conn.execute("SELECT name FROM students WHERE student_id = ?", (student_id,)).fetchone()
                    conn.close()
                    distance = round(float(dist), 1)
                    if not row:
                        student_id = "Unknown"
                        message = "Recognized label is not present in the student database."
                    else:
                        student_name = row['name']

                    # Auto mark attendance if period is active
                    if student_id != "Unknown" and active_period:
                        success, msg = mark_attendance_in_db(student_id, active_period)
                        attendance_marked = success
                        message = msg
                    elif student_id != "Unknown":
                        message = "Recognized (No Active Period)"
            else:
                message = "Unknown Face"
                distance = round(float(dist), 1)
                save_rejected_face(face_roi)

        # Color scheme: Green if recognized, Red if unknown
        box_color = (0, 255, 0) if student_id != "Unknown" else (0, 0, 255)
        cv2.rectangle(frame, (x, y), (x+w, y+h), box_color, 2)

        # Label background pill
        label_text = f"{student_name} ({student_id})" if student_id != "Unknown" else "Unknown Face"
        cv2.putText(frame, label_text, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, box_color, 2)

        results.append({
            'student_id': student_id,
            'student_name': student_name,
            'distance': distance,
            'attendance_marked': attendance_marked,
            'message': message,
            'bbox': [int(x), int(y), int(w), int(h)]
        })

    return frame, results
