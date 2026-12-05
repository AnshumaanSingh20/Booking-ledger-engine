const BASE_URL = '';

// State
let seats = [];
let currentSection = 'dashboard';

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    checkHealth();
    loadDashboard();
    setInterval(checkHealth, 30000);
});

// Navigation
function showSection(section) {
    currentSection = section;

    // Hide all sections
    document.querySelectorAll('section').forEach(s => s.classList.add('hidden'));

    // Show selected section
    document.getElementById(`${section}-section`).classList.remove('hidden');

    // Update nav active states
    document.querySelectorAll('nav button').forEach(btn => {
        btn.classList.remove('text-blue-600', 'border-blue-200', 'bg-blue-50');
        btn.classList.add('text-gray-600');
    });
    document.getElementById(`nav-${section}`).classList.remove('text-gray-600');
    document.getElementById(`nav-${section}`).classList.add('text-blue-600', 'border-blue-200', 'bg-blue-50');

    // Load section data
    if (section === 'dashboard') loadDashboard();
    if (section === 'reconcile') loadReconcile();
}

// Health Check
async function checkHealth() {
    try {
        const res = await fetch(`${BASE_URL}/health`);
        const data = await res.json();
        const indicator = document.getElementById('health-indicator');
        const text = document.getElementById('health-text');
        if (data.status === 'ok') {
            indicator.className = 'flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-green-100 text-green-700 border border-green-200';
            text.textContent = 'System Online';
        } else {
            indicator.className = 'flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-red-100 text-red-700 border border-red-200';
            text.textContent = 'System Degraded';
        }
    } catch (e) {
        document.getElementById('health-indicator').className = 'flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-red-100 text-red-700 border border-red-200';
        document.getElementById('health-text').textContent = 'System Offline';
    }
}

// Dashboard
async function loadDashboard() {
    try {
        const res = await fetch(`${BASE_URL}/bookings`);
        if (!res.ok) {
            // Endpoint may not exist yet; fallback to stats only
            throw new Error('Bookings endpoint not available');
        }
        const data = await res.json();
        seats = data.seats || [];
        renderStats(data);
        renderSeatMap(data.seats);
        renderRecentActivity(data.bookings || []);
    } catch (e) {
        // Fallback: fetch health and show empty state
        renderStats({ total: 0, available: 0, booked: 0, bookings: 0 });
        renderSeatMap([]);
        renderRecentActivity([]);
    }
}

function renderStats(data) {
    document.getElementById('stat-total').textContent = data.total || 0;
    document.getElementById('stat-available').textContent = data.available || 0;
    document.getElementById('stat-booked').textContent = data.booked || 0;
    document.getElementById('stat-bookings').textContent = data.bookings || 0;
}

function renderSeatMap(seatList) {
    const grid = document.getElementById('seat-grid');
    grid.innerHTML = '';

    if (!seatList || seatList.length === 0) {
        grid.innerHTML = '<div class="col-span-full text-center py-10 text-gray-400">No seats found</div>';
        return;
    }

    seatList.forEach(seat => {
        const div = document.createElement('div');
        div.className = `seat w-12 h-12 rounded-lg flex items-center justify-center text-sm font-bold border ${seat.status === 'booked' ? 'seat-booked' : 'seat-available'}`;
        div.textContent = seat.seat_number;
        div.title = `${seat.seat_number} - ${seat.status}`;
        div.onclick = () => {
            if (seat.status === 'available') {
                document.getElementById('seat-number').value = seat.seat_number;
                showSection('book');
            }
        };
        grid.appendChild(div);
    });
}

function renderRecentActivity(bookings) {
    const container = document.getElementById('recent-activity');
    if (!bookings || bookings.length === 0) {
        container.innerHTML = '<div class="text-center py-8 text-gray-400">No bookings yet</div>';
        return;
    }

    container.innerHTML = bookings.slice(0, 10).map(b => `
        <div class="flex items-center justify-between p-3 border-b border-gray-100 last:border-0">
            <div>
                <div class="font-medium text-gray-900">${b.seat_number || 'Unknown'}</div>
                <div class="text-sm text-gray-500">${b.user_id || 'Unknown user'} • $${b.amount || '0.00'}</div>
            </div>
            <span class="px-2 py-1 rounded-full text-xs font-medium ${b.status === 'confirmed' ? 'bg-green-100 text-green-700' : 'bg-yellow-100 text-yellow-700'}">
                ${b.status || 'pending'}
            </span>
        </div>
    `).join('');
}

async function refreshDashboard() {
    const btn = event.currentTarget;
    const original = btn.innerHTML;
    btn.innerHTML = '<svg class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg> Loading...';
    btn.disabled = true;

    await loadDashboard();

    btn.innerHTML = original;
    btn.disabled = false;
    showToast('Dashboard refreshed', 'success');
}

// Booking
async function handleBooking(e) {
    e.preventDefault();

    const btn = document.getElementById('book-btn');
    const original = btn.innerHTML;
    btn.innerHTML = '<svg class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg> Processing...';
    btn.disabled = true;

    const payload = {
        seat_number: document.getElementById('seat-number').value,
        user_id: document.getElementById('user-id').value,
        amount: document.getElementById('amount').value,
    };
    const idempotencyKey = document.getElementById('idempotency-key').value;

    try {
        const res = await fetch(`${BASE_URL}/book`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Idempotency-Key': idempotencyKey,
            },
            body: JSON.stringify(payload),
        });

        const data = await res.json();
        const resultDiv = document.getElementById('booking-result');

        if (res.ok) {
            resultDiv.className = 'mt-6 p-4 rounded-lg border border-green-200 bg-green-50 flex items-start gap-3';
            resultDiv.innerHTML = `
                <div class="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center text-green-600 font-bold mt-0.5">
                    ✓
                </div>
                <div>
                    <h4 class="font-bold text-green-800">Booking Confirmed</h4>
                    <p class="text-sm text-green-700 mt-1">
                        Seat <strong>${data.seat_number}</strong> booked for <strong>${data.user_id}</strong><br>
                        Amount: $${data.amount} • Status: ${data.status}<br>
                        Booking ID: #${data.booking_id}
                    </p>
                </div>
            `;
            resultDiv.classList.remove('hidden');
            showToast('Seat booked successfully!', 'success');

            // Clear form
            document.getElementById('booking-form').reset();

            // Refresh dashboard if visible
            if (currentSection === 'dashboard') await loadDashboard();
        } else {
            resultDiv.className = 'mt-6 p-4 rounded-lg border border-red-200 bg-red-50 flex items-start gap-3';
            resultDiv.innerHTML = `
                <div class="w-8 h-8 bg-red-100 rounded-full flex items-center justify-center text-red-600 font-bold mt-0.5">
                    !
                </div>
                <div>
                    <h4 class="font-bold text-red-800">Booking Failed</h4>
                    <p class="text-sm text-red-700 mt-1">${data.detail || 'Unknown error'}</p>
                </div>
            `;
            resultDiv.classList.remove('hidden');
            showToast(data.detail || 'Booking failed', 'error');
        }
    } catch (err) {
        showToast('Network error. Is the server running?', 'error');
    } finally {
        btn.innerHTML = original;
        btn.disabled = false;
    }
}

// Reconcile
async function loadReconcile() {
    try {
        const res = await fetch(`${BASE_URL}/admin/reconcile`);
        const data = await res.json();

        const debit = parseFloat(data.total_debit || 0).toFixed(2);
        const credit = parseFloat(data.total_credit || 0).toFixed(2);
        const diff = (parseFloat(debit) - parseFloat(credit)).toFixed(2);

        document.getElementById('recon-debit').textContent = `$${debit}`;
        document.getElementById('recon-credit').textContent = `$${credit}`;
        document.getElementById('table-debit').textContent = `$${debit}`;
        document.getElementById('table-credit').textContent = `$${credit}`;
        document.getElementById('table-diff').textContent = `$${diff}`;

        const statusDiv = document.getElementById('recon-status');
        if (data.matched) {
            statusDiv.className = 'px-4 py-2 rounded-full font-semibold text-sm bg-green-100 text-green-700';
            statusDiv.textContent = 'Balanced';
        } else {
            statusDiv.className = 'px-4 py-2 rounded-full font-semibold text-sm bg-red-100 text-red-700';
            statusDiv.textContent = 'MISMATCH';
        }

        showToast('Ledger reconciled', 'success');
    } catch (e) {
        showToast('Failed to load reconciliation', 'error');
    }
}

// Toast
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    const bgColor = type === 'success' ? 'bg-green-500' : type === 'error' ? 'bg-red-500' : 'bg-blue-500';
    toast.className = `${bgColor} text-white px-4 py-3 rounded-lg shadow-lg shadow-gray-200 flex items-start gap-3 slide-in`;
    toast.innerHTML = `
        <div class="w-5 h-5 mt-0.5 flex-shrink-0">
            ${type === 'success' ? '✓' : type === 'error' ? '!' : 'i'}
        </div>
        <div>
            <p class="text-sm font-medium">${message}</p>
        </div>
    `;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}
