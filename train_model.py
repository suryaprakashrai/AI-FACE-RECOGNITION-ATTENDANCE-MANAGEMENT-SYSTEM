import cv2
import os
import numpy as np
import json
from face_processing import prepare_face_roi

DATASET_DIR = os.path.join(os.path.dirname(__file__), 'dataset')
TRAINER_DIR = os.path.join(os.path.dirname(__file__), 'trainer')
TRAINER_FILE = os.path.join(TRAINER_DIR, 'trainer.yml')
LABELS_FILE = os.path.join(TRAINER_DIR, 'labels.json')

def train_recognizer():
    """Reads all dataset photos, trains LBPH Face Recognizer, and saves model yml + labels json."""
    if not hasattr(cv2, 'face') or not hasattr(cv2.face, 'LBPHFaceRecognizer_create'):
        return False, "OpenCV face module unavailable; install opencv-contrib-python."

    os.makedirs(TRAINER_DIR, exist_ok=True)

    faces = []
    labels = []
    label_map = {} # int_id -> student_id
    current_label = 1

    if not os.path.exists(DATASET_DIR):
        os.makedirs(DATASET_DIR)

    student_dirs = sorted(
        d for d in os.listdir(DATASET_DIR)
        if os.path.isdir(os.path.join(DATASET_DIR, d))
    )

    for student_id in student_dirs:
        student_path = os.path.join(DATASET_DIR, student_id)
        image_files = sorted(
            os.path.join(student_path, f)
            for f in os.listdir(student_path)
            if f.lower().endswith(('.jpg', '.png', '.jpeg'))
        )

        if not image_files:
            continue

        student_faces = []
        for img_path in image_files:
            img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                if cv2.Laplacian(img, cv2.CV_64F).var() < 20:
                    print(f"Skipping blurry training sample: {img_path}")
                    continue
                student_faces.append(prepare_face_roi(img))

        if len(student_faces) < 2:
            print(f"Skipping {student_id}: fewer than 2 usable face samples.")
            continue

        label_map[current_label] = student_id
        faces.extend(student_faces)
        labels.extend([current_label] * len(student_faces))

        current_label += 1

    if len(faces) == 0:
        return False, "No face samples found in dataset directory."

    sample_counts = np.unique(labels, return_counts=True)[1]
    if len(sample_counts) > 1 and sample_counts.max() > 3 * sample_counts.min():
        return False, "Training data is imbalanced; collect a similar number of usable samples per student."

    recognizer = cv2.face.LBPHFaceRecognizer_create(
        radius=1, neighbors=8, grid_x=8, grid_y=8
    )
    recognizer.train(faces, np.array(labels, dtype=np.int32))
    recognizer.write(TRAINER_FILE)

    with open(LABELS_FILE, 'w') as f:
        json.dump(label_map, f)

    return True, f"Successfully trained model with {len(faces)} face samples across {len(label_map)} students."

if __name__ == '__main__':
    status, msg = train_recognizer()
    print(msg)
