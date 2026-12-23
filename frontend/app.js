const API_BASE = "";

const elContainerId = document.getElementById("container-id");
const elRoomSelect = document.getElementById("room_id");
const elRoomsGrid = document.getElementById("rooms-grid");
const elResBody = document.getElementById("reservations-body");
const elForm = document.getElementById("reservation-form");
const elAlert = document.getElementById("alert-box");
const elEditId = document.getElementById("edit-id");
const elFormTitle = document.getElementById("form-title");
const elSubmitBtn = document.getElementById("submit-btn");
const elCancelEditBtn = document.getElementById("cancel-edit-btn");

const reservationsCache = new Map();

function showAlert(msg, type = "success") {
  if (!elAlert) return;
  elAlert.textContent = msg;
  elAlert.className = `alert ${type}`;
  clearTimeout(showAlert._timer);
  if (type === "success") {
    showAlert._timer = setTimeout(() => elAlert.classList.add("hidden"), 5000);
  }
}

function updateHandledBy(response, json) {
  const cid =
    (response && (response.headers.get("X-Container-Id") || response.headers.get("X-Handled-By"))) ||
    (json && (json.container_id || json.handled_by));
  if (cid && elContainerId) {
    elContainerId.textContent = cid;
  }
}

async function parseJsonSafe(response) {
  const text = await response.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch (_) {
    return { error: text };
  }
}

async function fetchRooms() {
  const res = await fetch(`${API_BASE}/api/rooms`);
  const json = await parseJsonSafe(res);
  updateHandledBy(res, json);

  if (!res.ok) {
    showAlert(json.error || json.message || "Gagal memuat daftar ruang.", "error");
    return;
  }

  const rooms = Array.isArray(json.data) ? json.data : [];
  elRoomSelect.innerHTML = rooms
    .map(r => `<option value="${r.id}">${r.name} (${r.type}, maks ${r.capacity} org)</option>`)
    .join("");

  elRoomsGrid.innerHTML = rooms
    .map(r => `
      <div class="room-item">
        <h3>${r.name}</h3>
        <div class="room-meta"><strong>Tipe:</strong> ${r.type}</div>
        <div class="room-meta"><strong>Kapasitas:</strong> ${r.capacity} orang</div>
        <div class="room-meta"><strong>Lokasi:</strong> ${r.location}</div>
        <div class="room-meta"><strong>Fasilitas:</strong> ${r.facilities}</div>
      </div>
    `)
    .join("");
}

async function fetchReservations() {
  const res = await fetch(`${API_BASE}/api/reservations`);
  const json = await parseJsonSafe(res);
  updateHandledBy(res, json);

  if (!res.ok) {
    showAlert(json.error || json.message || "Gagal memuat reservasi.", "error");
    return;
  }

  const items = Array.isArray(json.data) ? json.data : [];
  reservationsCache.clear();

  if (!items.length) {
    elResBody.innerHTML = `<tr><td colspan="6" class="empty-cell">Belum ada reservasi. Silakan buat reservasi baru.</td></tr>`;
    return;
  }

  elResBody.innerHTML = items
    .map(item => {
      reservationsCache.set(item.id, item);
      return `
        <tr>
          <td>#${item.id}</td>
          <td><strong>${item.room_name}</strong><br><small>${item.purpose}</small></td>
          <td>${item.booker_name}<br><small>${item.booker_nim || "-"}</small></td>
          <td>${item.date}<br><small>${item.start_time} - ${item.end_time}</small></td>
          <td><span class="badge ${item.status}">${item.status}</span></td>
          <td>
            ${item.status === "Pending" || item.status === "Confirmed"
              ? `<button class="btn btn-outline btn-sm" onclick="startEdit(${item.id})">Edit</button>`
              : ""}
            ${item.status === "Pending"
              ? `<button class="btn btn-outline btn-sm" onclick="updateStatus(${item.id}, 'Confirmed')">Konfirmasi</button>`
              : ""}
            ${item.status === "Confirmed"
              ? `<button class="btn btn-warn btn-sm" onclick="updateStatus(${item.id}, 'Selesai')">Selesai</button>`
              : ""}
            ${item.status === "Pending" || item.status === "Confirmed"
              ? `<button class="btn btn-outline btn-sm" onclick="updateStatus(${item.id}, 'Dibatalkan')">Batalkan</button>`
              : ""}
            <button class="btn btn-danger btn-sm" onclick="deleteReservation(${item.id})">Hapus</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

function startEdit(id) {
  const item = reservationsCache.get(id);
  if (!item) return;

  elEditId.value = item.id;
  document.getElementById("room_id").value = item.room_id;
  document.getElementById("booker_name").value = item.booker_name;
  document.getElementById("booker_nim").value = item.booker_nim || "";
  document.getElementById("purpose").value = item.purpose;
  document.getElementById("date").value = item.date;
  document.getElementById("start_time").value = item.start_time;
  document.getElementById("end_time").value = item.end_time;

  elFormTitle.textContent = `Edit Reservasi #${item.id}`;
  elSubmitBtn.textContent = "Update Reservasi";
  elCancelEditBtn.classList.remove("hidden");
}

function resetForm() {
  elForm.reset();
  elEditId.value = "";
  elFormTitle.textContent = "Buat Reservasi Baru";
  elSubmitBtn.textContent = "Simpan Reservasi";
  elCancelEditBtn.classList.add("hidden");
}

elCancelEditBtn.addEventListener("click", resetForm);

elForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    room_id: Number(document.getElementById("room_id").value),
    booker_name: document.getElementById("booker_name").value.trim(),
    booker_nim: document.getElementById("booker_nim").value.trim(),
    purpose: document.getElementById("purpose").value.trim(),
    date: document.getElementById("date").value,
    start_time: document.getElementById("start_time").value,
    end_time: document.getElementById("end_time").value,
  };

  const editId = elEditId.value;
  const url = editId ? `${API_BASE}/api/reservations/${editId}` : `${API_BASE}/api/reservations`;
  const method = editId ? "PUT" : "POST";

  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const json = await parseJsonSafe(res);
  updateHandledBy(res, json);

  if (!res.ok) {
    const errMsg = json.error || json.message || "Terjadi kesalahan.";
    showAlert(errMsg, "error");
    return;
  }

  showAlert(json.message || "Berhasil disimpan!", "success");
  resetForm();
  await fetchReservations();
});

async function updateStatus(id, status) {
  const res = await fetch(`${API_BASE}/api/reservations/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  const json = await parseJsonSafe(res);
  updateHandledBy(res, json);
  if (!res.ok) {
    showAlert(json.error || json.message || "Gagal memperbarui status.", "error");
    return;
  }
  showAlert(`Status reservasi #${id} diubah ke ${status}.`, "success");
  await fetchReservations();
}

async function deleteReservation(id) {
  if (!confirm(`Yakin hapus reservasi #${id}?`)) return;
  const res = await fetch(`${API_BASE}/api/reservations/${id}`, { method: "DELETE" });
  const json = await parseJsonSafe(res);
  updateHandledBy(res, json);
  if (!res.ok) {
    showAlert(json.error || json.message || "Gagal menghapus.", "error");
    return;
  }
  showAlert(json.message || "Reservasi dihapus.", "success");
  await fetchReservations();
}

document.getElementById("refresh-btn").addEventListener("click", async () => {
  await fetchReservations();
});

(async () => {
  await fetchRooms();
  await fetchReservations();
})();