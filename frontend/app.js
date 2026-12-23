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
const elFilterRoom = document.getElementById("filter-room");
const elFilterDate = document.getElementById("filter-date");
const elResetFilterBtn = document.getElementById("reset-filter-btn");

const reservationsById = new Map();
let alertTimer = null;

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showAlert(msg, type = "success") {
  if (alertTimer) clearTimeout(alertTimer);
  elAlert.textContent = msg;
  elAlert.className = `alert ${type}`;
  alertTimer = setTimeout(() => elAlert.classList.add("hidden"), 5000);
}

function updateHandledBy(response, json) {
  const cid = response.headers.get("X-Handled-By") || (json && (json.handled_by || json.container_id));
  if (cid && elContainerId) {
    const changed = elContainerId.textContent && elContainerId.textContent !== cid;
    elContainerId.textContent = cid;
    if (changed) {
      elContainerId.classList.remove("cid-flash");
      void elContainerId.offsetWidth;
      elContainerId.classList.add("cid-flash");
    }
  }
}

async function parseJsonSafe(res) {
  try {
    return await res.json();
  } catch {
    return {};
  }
}

async function fetchRooms() {
  try {
    const res = await fetch(`${API_BASE}/api/rooms`);
    const json = await parseJsonSafe(res);
    updateHandledBy(res, json);

    if (!res.ok || !Array.isArray(json.data)) {
      showAlert(json.error || "Gagal memuat daftar ruangan.", "error");
      return;
    }

    elRoomSelect.innerHTML = json.data
      .map(
        (r) =>
          `<option value="${r.id}">${escapeHtml(r.name)} (${escapeHtml(r.type)}, maks ${r.capacity} org)</option>`
      )
      .join("");

    if (elFilterRoom) {
      const prev = elFilterRoom.value;
      elFilterRoom.innerHTML =
        `<option value="">Semua Ruangan</option>` +
        json.data
          .map((r) => `<option value="${r.id}">${escapeHtml(r.name)}</option>`)
          .join("");
      elFilterRoom.value = prev;
    }

    elRoomsGrid.innerHTML = json.data
      .map(
        (r) => `
      <div class="room-item">
        <h3>${escapeHtml(r.name)}</h3>
        <div class="room-meta"><strong>Tipe:</strong> ${escapeHtml(r.type)}</div>
        <div class="room-meta"><strong>Kapasitas:</strong> ${r.capacity} orang</div>
        <div class="room-meta"><strong>Lokasi:</strong> ${escapeHtml(r.location || "-")}</div>
        <div class="room-meta"><strong>Fasilitas:</strong> ${escapeHtml(r.facilities || "-")}</div>
      </div>
    `
      )
      .join("");
  } catch {
    showAlert("Tidak dapat terhubung ke server API.", "error");
  }
}

function renderActionButtons(item) {
  const buttons = [];
  const isFinal = item.status === "Selesai" || item.status === "Dibatalkan";

  if (!isFinal) {
    buttons.push(
      `<button class="btn btn-outline btn-sm" type="button" onclick="startEdit(${item.id})">Edit</button>`
    );
  }
  if (item.status === "Pending") {
    buttons.push(
      `<button class="btn btn-success btn-sm" type="button" onclick="updateStatus(${item.id}, 'Confirmed')">Konfirmasi</button>`
    );
    buttons.push(
      `<button class="btn btn-warn btn-sm" type="button" onclick="updateStatus(${item.id}, 'Dibatalkan')">Batal</button>`
    );
  } else if (item.status === "Confirmed") {
    buttons.push(
      `<button class="btn btn-success btn-sm" type="button" onclick="updateStatus(${item.id}, 'Selesai')">Selesai</button>`
    );
    buttons.push(
      `<button class="btn btn-warn btn-sm" type="button" onclick="updateStatus(${item.id}, 'Dibatalkan')">Batal</button>`
    );
  }

  buttons.push(
    `<button class="btn btn-danger btn-sm" type="button" onclick="deleteReservation(${item.id})">Hapus</button>`
  );
  return `<div class="action-buttons">${buttons.join("")}</div>`;
}

async function fetchReservations() {
  try {
    const params = new URLSearchParams();
    if (elFilterRoom && elFilterRoom.value) params.set("room_id", elFilterRoom.value);
    if (elFilterDate && elFilterDate.value) params.set("date", elFilterDate.value);
    const query = params.toString() ? `?${params.toString()}` : "";

    const res = await fetch(`${API_BASE}/api/reservations${query}`);
    const json = await parseJsonSafe(res);
    updateHandledBy(res, json);

    if (!res.ok || !Array.isArray(json.data)) {
      elResBody.innerHTML = `<tr><td colspan="6" class="empty-cell">Gagal memuat data reservasi.</td></tr>`;
      return;
    }

    reservationsById.clear();
    json.data.forEach((item) => reservationsById.set(item.id, item));

    if (!json.data.length) {
      elResBody.innerHTML = `<tr><td colspan="6" class="empty-cell">Belum ada reservasi yang sesuai.</td></tr>`;
      return;
    }

    elResBody.innerHTML = json.data
      .map(
        (item) => `
      <tr>
        <td>#${item.id}</td>
        <td><strong>${escapeHtml(item.room_name)}</strong><br><small>${escapeHtml(item.purpose)}</small></td>
        <td>${escapeHtml(item.booker_name)}<br><small>${escapeHtml(item.booker_nim || "-")}</small></td>
        <td>${escapeHtml(item.date)}<br><small>${escapeHtml(item.start_time)} - ${escapeHtml(item.end_time)}</small></td>
        <td><span class="badge ${escapeHtml(item.status)}">${escapeHtml(item.status)}</span></td>
        <td>${renderActionButtons(item)}</td>
      </tr>
    `
      )
      .join("");
  } catch {
    elResBody.innerHTML = `<tr><td colspan="6" class="empty-cell">Gagal terhubung ke server API.</td></tr>`;
  }
}

function startEdit(id) {
  const item = reservationsById.get(id);
  if (!item) return;

  elEditId.value = item.id;
  document.getElementById("room_id").value = item.room_id;
  document.getElementById("booker_name").value = item.booker_name || "";
  document.getElementById("booker_nim").value = item.booker_nim || "";
  document.getElementById("purpose").value = item.purpose || "";
  document.getElementById("date").value = item.date || "";
  document.getElementById("start_time").value = item.start_time || "";
  document.getElementById("end_time").value = item.end_time || "";

  elFormTitle.textContent = `Edit Reservasi #${item.id}`;
  elSubmitBtn.textContent = "Update Reservasi";
  elCancelEditBtn.classList.remove("hidden");
  elForm.scrollIntoView({ behavior: "smooth", block: "nearest" });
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

  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const json = await parseJsonSafe(res);
    updateHandledBy(res, json);

    if (!res.ok) {
      showAlert(json.error || `Gagal menyimpan reservasi (HTTP ${res.status}).`, "error");
      return;
    }

    showAlert(json.message || "Berhasil disimpan!", "success");
    resetForm();
    await fetchReservations();
  } catch {
    showAlert("Gagal terhubung ke server API.", "error");
  }
});

async function updateStatus(id, status) {
  try {
    const res = await fetch(`${API_BASE}/api/reservations/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    const json = await parseJsonSafe(res);
    updateHandledBy(res, json);
    if (!res.ok) {
      showAlert(json.error || "Gagal memperbarui status.", "error");
      return;
    }
    showAlert(`Status reservasi #${id} diubah ke ${status}.`, "success");
    await fetchReservations();
  } catch {
    showAlert("Gagal terhubung ke server API.", "error");
  }
}

async function deleteReservation(id) {
  if (!confirm(`Yakin hapus reservasi #${id}?`)) return;
  try {
    const res = await fetch(`${API_BASE}/api/reservations/${id}`, { method: "DELETE" });
    const json = await parseJsonSafe(res);
    updateHandledBy(res, json);
    if (!res.ok) {
      showAlert(json.error || "Gagal menghapus.", "error");
      return;
    }
    showAlert(json.message || "Reservasi dihapus.", "success");
    if (String(elEditId.value) === String(id)) resetForm();
    await fetchReservations();
  } catch {
    showAlert("Gagal terhubung ke server API.", "error");
  }
}

document.getElementById("refresh-btn").addEventListener("click", async () => {
  await fetchReservations();
});

if (elFilterRoom) {
  elFilterRoom.addEventListener("change", fetchReservations);
}
if (elFilterDate) {
  elFilterDate.addEventListener("change", fetchReservations);
}
if (elResetFilterBtn) {
  elResetFilterBtn.addEventListener("click", () => {
    if (elFilterRoom) elFilterRoom.value = "";
    if (elFilterDate) elFilterDate.value = "";
    fetchReservations();
  });
}

(async () => {
  await fetchRooms();
  await fetchReservations();
})();
