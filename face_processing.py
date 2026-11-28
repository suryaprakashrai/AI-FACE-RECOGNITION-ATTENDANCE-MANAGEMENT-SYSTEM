import cv2
import os


FACE_SIZE = (200, 200)
LOCAL_HAAR_PATH = os.path.join(
    os.path.dirname(__file__), "models", "haarcascade_frontalface_default.xml"
)
HAAR_PATH = (
    LOCAL_HAAR_PATH
    if os.path.exists(LOCAL_HAAR_PATH)
    else cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)
_face_cascade = cv2.CascadeClassifier(HAAR_PATH)

if _face_cascade.empty():
    raise RuntimeError(f"Could not load Haar face cascade: {HAAR_PATH}")


def detect_faces(gray_image):
    """Detect frontal faces, retrying on contrast-equalized input in poor lighting."""
    faces = _face_cascade.detectMultiScale(
        gray_image, scaleFactor=1.05, minNeighbors=5, minSize=(30, 30)
    )
    if len(faces) == 0:
        equalized = cv2.createCLAHE(
            clipLimit=2.0, tileGridSize=(8, 8)
        ).apply(gray_image)
        faces = _face_cascade.detectMultiScale(
            equalized, scaleFactor=1.05, minNeighbors=4, minSize=(30, 30)
        )
    return faces


def prepare_face_roi(face_image):
    """Normalize lighting and size so enrollment and recognition use the same input."""
    if len(face_image.shape) == 3:
        gray = cv2.cvtColor(face_image, cv2.COLOR_BGR2GRAY)
    else:
        gray = face_image

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    normalized = clahe.apply(gray)
    return cv2.resize(normalized, FACE_SIZE, interpolation=cv2.INTER_AREA)
