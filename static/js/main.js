// Global UI Handlers, Dark Mode, Toast Notifications, and Realtime Clock

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    startLiveClock();
    checkActivePeriod();
    setInterval(checkActivePeriod, 30000); // refresh active period status every 30s
});

// Theme Switcher
function initTheme() {
    const savedTheme = localStorage.getItem('theme') || 'light';
    document.documentElement.setAttribute('data-theme', savedTheme);
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
}

// Live Clock
function startLiveClock() {
    const timeEl = document.getElementById('live-clock-time');
    const dateEl = document.getElementById('live-clock-date');
    
    function updateClock() {
        const now = new Date();
        if (timeEl) timeEl.innerText = now.toLocaleTimeString();
        if (dateEl) dateEl.innerText = now.toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'short', day: 'numeric' });
    }
    updateClock();
    setInterval(updateClock, 1000);
}

// Active Period Checker Header Badge
async function checkActivePeriod() {
    const badgeEl = document.getElementById('topbar-active-period');
    if (!badgeEl) return;

    try {
        const res = await fetch('/api/dashboard_metrics');
        const data = await res.json();
        if (data.active_period) {
            const p = data.active_period;
            const replacement = p.is_replacement ? ' · Replacement' : '';
            badgeEl.innerHTML = `<i class="fas fa-dot-circle text-success"></i> Period ${p.period_number}: ${p.subject} (${p.start_time} - ${p.end_time})${replacement}`;
            badgeEl.className = 'active-period-badge';
        } else {
            badgeEl.innerHTML = `<i class="fas fa-minus-circle text-secondary"></i> No Active Class Currently`;
            badgeEl.className = 'active-period-badge text-muted border-secondary';
        }
    } catch (e) {
        console.error("Active period check failed:", e);
    }
}

// Toast System
function showToast(message, type = 'info') {
    let container = document.getElementById('toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `<i class="fas ${type === 'success' ? 'fa-check-circle' : type === 'danger' ? 'fa-exclamation-triangle' : 'fa-info-circle'}"></i> ${message}`;

    container.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 4000);
}

// Modal Helpers
function openModal(modalId) {
    const m = document.getElementById(modalId);
    if (m) m.classList.add('active');
}

function closeModal(modalId) {
    const m = document.getElementById(modalId);
    if (m) m.classList.remove('active');
}
