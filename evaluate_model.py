"""Held-out LBPH parameter and rejection-threshold evaluation.

For meaningful unknown-face calibration, pass a separate directory of face crops
belonging to people absent from the training dataset using --unknown-dir.
"""
import argparse
import itertools
import os
import random

import cv2
import numpy as np

from face_processing import prepare_face_roi


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
THRESHOLDS = range(30, 91, 10)


def load_dataset(dataset_dir):
    samples = {}
    for person_id in sorted(os.listdir(dataset_dir)):
        person_dir = os.path.join(dataset_dir, person_id)
        if not os.path.isdir(person_dir):
            continue
        images = []
        for filename in sorted(os.listdir(person_dir)):
            if not filename.lower().endswith(IMAGE_EXTENSIONS):
                continue
            image = cv2.imread(os.path.join(person_dir, filename), cv2.IMREAD_GRAYSCALE)
            if image is not None and cv2.Laplacian(image, cv2.CV_64F).var() >= 20:
                images.append(prepare_face_roi(image))
        if len(images) >= 2:
            samples[person_id] = images
    return samples


def load_unknown_faces(unknown_dir):
    unknowns = []
    if not unknown_dir:
        return unknowns
    for root, _, filenames in os.walk(unknown_dir):
        for filename in sorted(filenames):
            if filename.lower().endswith(IMAGE_EXTENSIONS):
                image = cv2.imread(os.path.join(root, filename), cv2.IMREAD_GRAYSCALE)
                if image is not None and cv2.Laplacian(image, cv2.CV_64F).var() >= 20:
                    unknowns.append(prepare_face_roi(image))
    return unknowns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=os.path.join(os.path.dirname(__file__), "dataset"))
    parser.add_argument("--unknown-dir", help="Face crops from people absent from --dataset")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not hasattr(cv2, "face") or not hasattr(cv2.face, "LBPHFaceRecognizer_create"):
        raise RuntimeError("OpenCV face module unavailable; install opencv-contrib-python.")

    random.seed(args.seed)
    samples = load_dataset(args.dataset)
    if len(samples) < 2:
        raise RuntimeError("Evaluation requires at least two identities with two usable images each.")

    person_ids = sorted(samples)
    label_by_id = {person_id: label for label, person_id in enumerate(person_ids)}
    train_faces, train_labels, known_test = [], [], []
    for person_id, images in samples.items():
        shuffled = images[:]
        random.shuffle(shuffled)
        split = max(1, min(len(shuffled) - 1, int(len(shuffled) * 0.75)))
        label = label_by_id[person_id]
        train_faces.extend(shuffled[:split])
        train_labels.extend([label] * split)
        known_test.extend((image, label) for image in shuffled[split:])

    unknown_test = load_unknown_faces(args.unknown_dir)
    class_names = person_ids + ["Unknown"]
    unknown_column = len(person_ids)
    best = None

    for radius, neighbors, grid_x, grid_y in itertools.product(
        (1, 2), (8, 12), (8, 10), (8, 10)
    ):
        recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=radius, neighbors=neighbors, grid_x=grid_x, grid_y=grid_y
        )
        recognizer.train(train_faces, np.asarray(train_labels, dtype=np.int32))
        predictions = [
            (true_label, *recognizer.predict(image)) for image, true_label in known_test
        ]
        unknown_predictions = [recognizer.predict(image) for image in unknown_test]

        for threshold in THRESHOLDS:
            matrix = np.zeros((len(class_names), len(class_names)), dtype=np.int32)
            for true_label, predicted_label, distance in predictions:
                predicted = predicted_label if distance <= threshold else unknown_column
                matrix[true_label, predicted] += 1
            for predicted_label, distance in unknown_predictions:
                predicted = predicted_label if distance <= threshold else unknown_column
                matrix[unknown_column, predicted] += 1

            recalls = []
            evaluated_classes = range(len(class_names)) if unknown_test else range(len(person_ids))
            for row in evaluated_classes:
                row_total = matrix[row].sum()
                if row_total:
                    recalls.append(matrix[row, row] / row_total)
            macro_recall = float(np.mean(recalls)) if recalls else 0.0
            result = (macro_recall, radius, neighbors, grid_x, grid_y, threshold, matrix)
            if best is None or result[0] > best[0]:
                best = result

    score, radius, neighbors, grid_x, grid_y, threshold, matrix = best
    print(
        f"Best held-out macro recall: {score:.3f}; "
        f"LBPH(radius={radius}, neighbors={neighbors}, grid_x={grid_x}, "
        f"grid_y={grid_y}), distance threshold={threshold}"
    )
    print("Confusion matrix (rows=true, columns=predicted):")
    print("labels:", ", ".join(class_names))
    print(matrix)
    if not unknown_test:
        print(
            "No unknown-face validation samples were supplied. This threshold only "
            "reflects known-person validation; it cannot estimate false acceptance."
        )
    print(
        "Caution: random image splits can leak near-duplicate webcam frames. "
        "Prefer separate capture sessions for the final validation."
    )


if __name__ == "__main__":
    main()
