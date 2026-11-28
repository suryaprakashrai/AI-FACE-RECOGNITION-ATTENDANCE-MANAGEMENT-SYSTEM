// Webcam Face Enrollment & 20 Photo Sampler Script

let captureStream = null;
let currentStudentId = null;
let currentCount = 0;
let isCapturing = false;

async function openFaceCaptureModal(studentId, studentName) {
    currentStudentId = studentId;
    currentCount = 0;
    isCapturing = false;

    document.getElementById('capture-student-name').innerText = `${studentName} (${studentId})`;
    document.getElementById('capture-progress-text').innerText = "0 / 20 photos captured";
    document.getElementById('capture-progress-bar').style.width = "0%";
    document.getElementById('btn-start-capture').disabled = false;
    document.getElementById('btn-start-capture').innerText = "Start 20 Photo Capture";

    openModal('faceCaptureModal');

    try {
        captureStream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 1280 },
                height: { ideal: 720 },
                facingMode: { ideal: 'user' }
            }
        });
        const videoEl = document.getElementById('capture-video');
        videoEl.srcObject = captureStream;
    } catch (err) {
        showToast("Error accessing camera: " + err.message, "danger");
    }
}

function closeFaceCaptureModal() {
    isCapturing = false;
    if (captureStream) {
        captureStream.getTracks().forEach(track => track.stop());
        captureStream = null;
    }
    closeModal('faceCaptureModal');
}

async function startAutoCapture() {
    if (!currentStudentId || isCapturing) return;

    isCapturing = true;
    const btn = document.getElementById('btn-start-capture');
    btn.disabled = true;
    btn.innerText = "Capturing Face Samples...";

    const video = document.getElementById('capture-video');
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;

    for (let i = 1; i <= 20; i++) {
        if (!isCapturing) break;

        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.9);

        const formData = new FormData();
        formData.append('student_id', currentStudentId);
        formData.append('count', i);
        formData.append('image', dataUrl);

        try {
            const res = await fetch('/api/students/capture_frame', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                currentCount = i;
                const pct = Math.round((currentCount / 20) * 100);
                document.getElementById('capture-progress-text').innerText = `${currentCount} / 20 photos captured`;
                document.getElementById('capture-progress-bar').style.width = `${pct}%`;
            } else {
                showToast(data.message, "danger");
                i--; // Retry photo if no face detected
            }
        } catch (e) {
            console.error("Capture error:", e);
        }

        // Delay between captures (150ms)
        await new Promise(r => setTimeout(r, 150));
    }

    if (currentCount >= 20) {
        showToast("20 Photos Captured! Training AI Model now...", "success");
        btn.innerText = "Training AI Model...";
        await trainAIModel();
    }
}

async function trainAIModel() {
    try {
        const res = await fetch('/api/train_model', { method: 'POST' });
        const data = await res.json();
        if (data.success) {
            showToast(data.message, "success");
            closeFaceCaptureModal();
            if (typeof loadStudentsTable === 'function') loadStudentsTable();
        } else {
            showToast("Training failed: " + data.message, "danger");
        }
    } catch (err) {
        showToast("Error training model: " + err.message, "danger");
    }
}
