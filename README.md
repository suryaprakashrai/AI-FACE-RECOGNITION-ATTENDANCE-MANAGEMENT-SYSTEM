# AI Face Recognition Attendance Management System for College

A full-stack, offline-capable **AI Face Recognition Attendance Management System** built with **Python Flask, SQLite, OpenCV, HTML5, Vanilla CSS3, JavaScript, FullCalendar.js, and Chart.js**.

---

## 🌟 Key Features

1. **Admin Login System**: Secure authentication with hashed passwords (`Werkzeug`). Session protection. Default credentials (`admin` / `admin123`).
2. **Interactive Dashboard**: Real-time stats (Total Students, Present Today, Absent Today, Attendance %), Active Period status card, Notifications panel (absent students today, low attendance <75% warnings), and Chart.js visual analytics.
3. **Student Directory**: Add, edit, search, filter, and delete students. Automated **20-photo facial dataset capture** via browser webcam & instant AI training.
4. **AI Face Recognition Engine**: Real-time face detection & recognition powered by OpenCV Haar Cascades and LBPH Recognizer (works 100% offline on Windows without requiring heavy C++ compilers). Includes real-time bounding box canvas overlay and Web Audio API attendance chime alerts.
5. **Timetable Rules**: Automated lookup of active period based on day of week and system clock. Prevents duplicate attendance marking per period.
6. **Calendar Integration**: FullCalendar.js integration displaying Present days in Green, Holidays in Blue, Sunday disabled, with interactive date-click attendance logs.
7. **Reports & Multi-Format Exports**: Export attendance logs to **CSV, Excel (.xls), and printable PDF** formats. Filter by date range, department, and subject.
8. **Settings & Utilities**: Customize college branding, attendance threshold %, manage academic holidays, and perform **Database Backup & Restore** (`database.db`).
9. **Modern Responsive UI**: Modern design with dark mode switcher, toast notifications, cards, and modal dialogs.

---

## 📁 Project Directory Structure

```text
CollegeAttendance/
├── app.py                   # Main Flask application & routing API
├── database.py              # SQLite database schema, connections, and seed data
├── capture_faces.py         # Face capture & dataset processor
├── train_model.py           # OpenCV LBPH model trainer script
├── recognition.py           # Real-time face recognition & attendance rules module
├── requirements.txt         # Dependencies list
├── README.md                # Installation and user guide
├── dataset/                 # Captured facial images organized by student ID
├── trainer/                 # Trained model files (trainer.yml, labels.json)
├── exports/                 # Generated export files (CSV, Excel, PDF)
├── templates/
│   ├── base.html            # Core layout wrapper with sidebar & navbar
│   ├── login.html           # Admin login interface
│   ├── dashboard.html       # Metrics summary, charts, notifications
│   ├── students.html        # Student management & 20-photo capture modal
│   ├── attendance.html      # Live camera attendance scanner & manual override
│   ├── timetable.html       # Weekly schedule manager (Mon-Sat periods)
│   ├── calendar.html        # FullCalendar view with present/absent/holiday status
│   ├── reports.html         # Custom report generator & export triggers
│   ├── reports_print.html   # PDF print layout
│   └── settings.html        # System settings, holidays, DB backup & restore
└── static/
    ├── css/
    │   └── style.css        # Responsive CSS styling & dark mode variables
    ├── js/
    │   ├── main.js          # UI helpers, clock, dark mode, toast alerts
    │   ├── face_capture.js  # Webcam dataset sampler & progress bar
    │   └── attendance.js    # Realtime camera scanner, canvas bounding box & audio chime
    └── images/
```

---

## 🚀 How to Run the Project

### Step 1: Open Terminal / Command Prompt
Navigate to the project folder:
```powershell
cd "c:\Users\HP\Downloads\New folder"
```

### Step 2: Install Python Dependencies
Create a virtual environment, then use its Python interpreter both to install dependencies and to run the app:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Note: `opencv-contrib-python` provides the native LBPH Face Recognizer out of the box on Windows without needing Visual Studio C++ compilers!)*

### Step 3: Launch the Application
Run `app.py`:
```powershell
.\.venv\Scripts\python.exe app.py
```

### Step 4: Open in Web Browser
Open your browser and navigate to:
```text
http://127.0.0.1:5000
```

---

## 🔑 Default Login Credentials

- **Username**: `admin`
- **Password**: `admin123`

*(Password can be updated anytime under **System Settings**)*

---

## 📖 Quick Usage Walkthrough

1. **Register Students**:
   - Navigate to **Student Directory** -> Click **Register New Student**.
   - Fill in details (Student ID, Name, Department, Semester, Section).
   - Click the **Face** button next to the registered student -> Click **Start 20 Photo Capture**.
   - Stand in front of your webcam while the system captures 20 photos and automatically trains the AI model!

2. **Setup Timetable**:
   - Go to **Timetable** to create class period time slots for each day of the week (e.g. Period 1 from 09:00 to 09:50).

3. **Schedule a Class Replacement**:
   - Open **Class Replacement**, choose the date and scheduled period, then select the replacement staff member and subject being taught.
   - Save the assignment before the class. The active-period display and attendance records automatically use the replacement for that date and period; removing the assignment restores the regular timetable.

4. **Take Attendance**:
   - Go to **Live Attendance** -> Click **Start Attendance Scanner**.
   - When students stand in front of the camera, the system detects their faces, verifies their identity, checks if a class period is active, plays an audio chime, and records attendance in SQLite!

5. **View Calendar & Reports**:
   - Check the **Calendar** page to see present and holiday days visually.
   - Go to **Reports & Export** to filter logs and download **CSV**, **Excel**, or **PDF** files!

## Face Recognition Accuracy and Evaluation

- The configured environment uses `opencv-contrib-python` (OpenCV 4.13.0.92), Haar frontal-face detection, and LBPH. The scanner requests 1280x720 but uses the camera's actual supported resolution. The bundled data contains 5 identities with 20 images each.
- Enrollment, training, and live prediction share grayscale, CLAHE illumination normalization, and 200x200 resizing in `face_processing.py`. Haar scans at a finer scale for faces down to 30 pixels and retries using CLAHE when its initial pass finds no face. Haar remains sensitive to profile views and occlusion; no YuNet/SSD model is bundled, so those detectors are not enabled.
- Keep 30-100 sharp images per person, balanced across identities, and vary angle, expression, distance, and lighting. Capture separate sessions for testing; adjacent webcam frames are near duplicates and make random holdouts overstate accuracy. Training skips unreadable/blurred samples and warns/fails on severe class imbalance.
- LBPH `predict()` returns a distance, not a probability; lower is a closer match. The app's threshold of 60 is a conservative starting point, not a calibrated confidence. Test it on a held-out validation set containing both enrolled people and unknown people.
- Run `.\.venv\Scripts\python.exe evaluate_model.py` for a stratified holdout, confusion matrix, and a small search over radius, neighbors, grid size, and rejection threshold. To calibrate unknown rejection, pass cropped faces of people not present in the training dataset: `.\.venv\Scripts\python.exe evaluate_model.py --unknown-dir path\to\unknown-face-crops`. The utility warns when unknown examples are absent, since known-only accuracy cannot measure false acceptance.
- The live scanner displays face boxes and LBPH distance. To optionally save crops rejected by the LBPH threshold for local debugging, set `SAVE_REJECTED_FACES=1` before starting Flask. Rejected face crops are biometric data; this is disabled by default, saved locally under `debug_faces/`, and should be removed after debugging.
- For misses, check that the face is at least 30 pixels wide, well lit, frontal, and not blurry; confirm the Haar XML loads and each identity has at least two usable images. For wrong matches, increase the LBPH distance strictness only after comparing false-reject and false-accept rates on validation data. If profile faces, masks, or large appearance changes are required, LBPH/Haar is a poor fit; use a YuNet/SSD detector and an ArcFace/FaceNet embedding model with a properly licensed pretrained model.
