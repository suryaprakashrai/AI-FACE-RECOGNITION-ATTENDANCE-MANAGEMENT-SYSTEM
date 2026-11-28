// Realtime AI Face Attendance Scanner Script

let scannerStream = null;
let scannerInterval = null;
let isScannerRunning = false;
let isFrameProcessing = false;

// Web Audio Chime Generator
function playAttendanceChime() {
    try {
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(587.33, audioCtx.currentTime); // D5
        osc.frequency.exponentialRampToValueAtTime(880, audioCtx.currentTime + 0.2); // A5
        gain.gain.setValueAtTime(0.3, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.4);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start();
        osc.stop(audioCtx.currentTime + 0.4);
    } catch (e) {
        console.log("Audio play allowed after user gesture.");
    }
}

async function startAttendanceScanner() {
    if (isScannerRunning) return;

    try {
        // Call backend to activate scanner state
        const res = await fetch('/api/start_attendance', { method: 'POST' });
        const data = await res.json();
        if (!data.success) {
            showToast(data.message, "danger");
            return;
        }

        scannerStream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 1280 },
                height: { ideal: 720 },
                facingMode: { ideal: 'user' }
            }
        });
        const video = document.getElementById('scanner-video');
        video.srcObject = scannerStream;
        await video.play();

        isScannerRunning = true;
        document.getElementById('btn-start-scanner').style.display = 'none';
        document.getElementById('btn-stop-scanner').style.display = 'inline-flex';
        document.getElementById('scanner-status-text').innerText = "LIVE SCANNER ACTIVE";
        document.getElementById('scanner-status-text').className = "badge badge-success p-2";

        showToast("AI Scanner Active! Hold face in front of camera.", "info");

        // Start processing frames
        scannerInterval = setInterval(captureAndProcessFrame, 400);

    } catch (err) {
        showToast("Camera access error: " + err.message, "danger");
    }
}

async function stopAttendanceScanner() {
    if (!isScannerRunning) return;

    isScannerRunning = false;
    if (scannerInterval) clearInterval(scannerInterval);

    if (scannerStream) {
        scannerStream.getTracks().forEach(track => track.stop());
        scannerStream = null;
    }

    const canvas = document.getElementById('scanner-canvas');
    if (canvas) {
        const ctx = canvas.getContext('2d');
        ctx.clearRect(0, 0, canvas.width, canvas.height);
    }

    document.getElementById('btn-start-scanner').style.display = 'inline-flex';
    document.getElementById('btn-stop-scanner').style.display = 'none';
    document.getElementById('scanner-status-text').innerText = "SCANNER STOPPED";
    document.getElementById('scanner-status-text').className = "badge badge-danger p-2";

    await fetch('/api/stop_attendance', { method: 'POST' });
    showToast("Attendance Scanner Stopped.", "warning");
}

async function captureAndProcessFrame() {
    if (!isScannerRunning || isFrameProcessing) return;

    const video = document.getElementById('scanner-video');
    const canvas = document.getElementById('scanner-canvas');
    if (!video || !canvas) return;

    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;

    const offscreen = document.createElement('canvas');
    offscreen.width = canvas.width;
    offscreen.height = canvas.height;
    const offCtx = offscreen.getContext('2d');
    offCtx.drawImage(video, 0, 0, offscreen.width, offscreen.height);

    isFrameProcessing = true;
    const dataUrl = offscreen.toDataURL('image/jpeg', 0.9);

    try {
        const response = await fetch('/api/process_webcam_frame', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image: dataUrl })
        });
        const data = await response.json();

        if (data.success) {
            drawBoundingBoxes(data.results, canvas);
            
            // Check if any face marked attendance
            data.results.forEach(res => {
                if (res.attendance_marked) {
                    playAttendanceChime();
                    showToast(`ATTENDANCE MARKED: ${res.student_name} (${res.student_id})`, "success");
                    if (typeof loadTodayAttendanceLogs === 'function') loadTodayAttendanceLogs();
                }
            });
        }
    } catch (e) {
        console.error("Frame processing error:", e);
    } finally {
        isFrameProcessing = false;
    }
}

function drawBoundingBoxes(results, canvas) {
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    results.forEach(r => {
        const [x, y, w, h] = r.bbox;
        const isRecognized = r.student_id !== "Unknown";
        
        ctx.strokeStyle = isRecognized ? '#10b981' : '#ef4444';
        ctx.lineWidth = 3;
        ctx.strokeRect(x, y, w, h);

        // Fill label box
        ctx.fillStyle = isRecognized ? '#10b981' : '#ef4444';
        const label = isRecognized
            ? `${r.student_name} (d=${r.distance})`
            : (r.distance === null ? "Unknown Face" : `Unknown (d=${r.distance})`);
        ctx.font = "bold 16px Inter, sans-serif";
        const textWidth = ctx.measureText(label).width;

        ctx.fillRect(x, y > 30 ? y - 30 : y, textWidth + 16, 26);
        ctx.fillStyle = '#ffffff';
        ctx.fillText(label, x + 8, y > 30 ? y - 10 : y + 20);
    });
}
