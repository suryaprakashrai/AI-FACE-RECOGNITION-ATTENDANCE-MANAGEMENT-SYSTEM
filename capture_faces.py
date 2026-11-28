import cv2 # type: ignore  # type: ignore[import-not-found]  # pyright: ignore[reportMissingImports]
import os
import numpy as np # type: ignore
from face_processing import detect_faces, prepare_face_roi # type: ignore

DATASET_DIR = os.path.join(os.path.dirname(__file__), 'dataset')

def prepare_student_dir(student_id):
    student_path = os.path.join(DATASET_DIR, str(student_id))
    if not os.path.exists(student_path):
        os.makedirs(student_path)
    return student_path

def process_and_save_frame(student_id, frame, count):
    """Detect face in frame, crop, grayscale, resize, and save as image."""
    student_dir = prepare_student_dir(student_id)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detect_faces(gray)

    if len(faces) > 0:
        (x, y, w, h) = max(faces, key=lambda face: face[2] * face[3])
        face_img = gray[y:y+h, x:x+w]
        face_img = prepare_face_roi(face_img)
        file_path = os.path.join(student_dir, f"{count}.jpg")
        cv2.imwrite(file_path, face_img)
        return True, (x, y, w, h)
    return False, None

def save_base64_face(student_id, image_bytes, count):
    """Processes base64 frame payload from web client."""
    nparr = np.frombuffer(image_bytes, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        return False
    success, _ = process_and_save_frame(student_id, frame, count)
    return success
