import sqlite3
import os
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), 'database.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Admin table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Departments table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            code TEXT UNIQUE NOT NULL
        )
    ''')

    # Semesters table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS semesters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            number INTEGER UNIQUE NOT NULL
        )
    ''')

    # Subjects table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            department_id INTEGER,
            FOREIGN KEY (department_id) REFERENCES departments (id)
        )
    ''')

    # Students table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            semester INTEGER NOT NULL,
            section TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            face_enrolled INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Timetable table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day_of_week TEXT NOT NULL,
            period_number INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            subject TEXT NOT NULL,
            faculty TEXT NOT NULL,
            room_number TEXT NOT NULL
        )
    ''')

    # One-off staff and subject changes for a specific calendar date and period
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS class_replacements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            replacement_date TEXT NOT NULL,
            period_number INTEGER NOT NULL,
            subject TEXT NOT NULL,
            faculty TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (replacement_date, period_number)
        )
    ''')

    # Attendance table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            name TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            subject TEXT NOT NULL,
            faculty TEXT NOT NULL,
            period INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Present',
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students (student_id)
        )
    ''')

    # Holidays table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS holidays (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT UNIQUE NOT NULL,
            description TEXT NOT NULL
        )
    ''')

    # Settings table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE NOT NULL,
            value TEXT NOT NULL
        )
    ''')

    # Seed Default Admin
    cursor.execute("SELECT count(*) FROM admin")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
            ('admin', generate_password_hash('admin123'))
        )

    # Seed Default Settings
    default_settings = [
        ('college_name', 'Global Institute of Technology'),
        ('logo_url', '/static/images/logo.png'),
        ('semester_start', '2026-01-01'),
        ('semester_end', '2026-06-30'),
        ('required_attendance_pct', '75'),
        ('default_camera', '0'),
        ('theme', 'light')
    ]
    for key, val in default_settings:
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))

    # Seed Initial Departments
    # Replace the former CSE option with the current undergraduate programs.
    cursor.execute('''
        DELETE FROM departments
        WHERE name IN (
            'Computer Science & Engineering',
            'Information Technology',
            'Electronics & Comm. Eng.'
        )
    ''')
    depts = [
        ('BCA', 'BCA'),
        ('BCom', 'BCOM'),
        ('BBA', 'BBA'),
        ('BBA Aviation', 'BBA-AVIATION')
    ]
    for name, code in depts:
        cursor.execute("INSERT OR IGNORE INTO departments (name, code) VALUES (?, ?)", (name, code))

    # Seed Semesters
    cursor.execute("DELETE FROM semesters WHERE number IN (7, 8)")
    for i in range(1, 7):
        cursor.execute("INSERT OR IGNORE INTO semesters (name, number) VALUES (?, ?)", (f'Semester {i}', i))

    # Seed Sample Timetable if empty
    cursor.execute("SELECT count(*) FROM timetable")
    if cursor.fetchone()[0] == 0:
        sample_timetable = [
            ('Monday', 1, '09:00', '09:50', 'Data Structures', 'Dr. Alan Turing', 'Lab 101'),
            ('Monday', 2, '10:00', '10:50', 'Database Systems', 'Prof. Ada Lovelace', 'Room 202'),
            ('Monday', 3, '11:00', '11:50', 'Artificial Intelligence', 'Dr. Andrew Ng', 'Room 305'),
            ('Tuesday', 1, '09:00', '09:50', 'Computer Networks', 'Prof. Bob Kahn', 'Room 201'),
            ('Tuesday', 2, '10:00', '10:50', 'Data Structures', 'Dr. Alan Turing', 'Lab 101'),
            ('Wednesday', 1, '09:00', '09:50', 'Artificial Intelligence', 'Dr. Andrew Ng', 'Room 305'),
            ('Thursday', 1, '09:00', '09:50', 'Software Engineering', 'Prof. Martin Fowler', 'Room 104'),
            ('Friday', 1, '09:00', '09:50', 'Web Technologies', 'Dr. Tim Berners-Lee', 'Lab 102')
        ]
        for row in sample_timetable:
            cursor.execute('''
                INSERT INTO timetable (day_of_week, period_number, start_time, end_time, subject, faculty, room_number)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', row)

    conn.commit()
    conn.close()

if __name__ == '__main__':
    init_db()
    print("Database initialized successfully!")
