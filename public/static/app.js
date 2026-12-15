const money = (value) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(value);
const timeLabel = (value) =>
  new Intl.DateTimeFormat("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "Asia/Jakarta",
  }).format(new Date(value));
const dateTimeLabel = (value) =>
  new Intl.DateTimeFormat("id-ID", {
    weekday: "long",
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "Asia/Jakarta",
  }).format(new Date(value));
const dayKey = (value) =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Jakarta",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(value));
const escapeHtml = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (char) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[char],
  );

const grid = document.querySelector("#movieGrid");
const picker = document.querySelector("#datePicker");
const modal = document.querySelector("#modal");
const content = document.querySelector("#modalContent");
let movies = [];
let dates = [];
let activeDate = 0;
let selected = new Set();
let current = null;
let countdown = null;
let lastTrigger = null;
let currentUser = null;

function renderAuth() {
  const area = document.querySelector("#authArea");
  if (!area) return;
  if (!currentUser) {
    area.innerHTML = '<a class="login-link" href="/auth/google">Masuk dengan Google</a>';
    return;
  }
  area.innerHTML = `<div class="user-chip">${currentUser.picture ? `<img src="${escapeHtml(currentUser.picture)}" alt="">` : '<span class="user-initial">' + escapeHtml(currentUser.name.slice(0, 1).toUpperCase()) + '</span>'}<span>${escapeHtml(currentUser.name.split(" ")[0])}</span></div><a class="login-link" href="${currentUser.role === "admin" ? "/admin" : "/account"}">${currentUser.role === "admin" ? "Panel admin" : "Pesanan saya"}</a><form action="/auth/logout" method="post"><button class="logout-link">Keluar</button></form>`;
}

function renderDates() {
  picker.innerHTML = dates
    .map((date, index) => {
      const label =
        index === 0
          ? "Hari ini"
          : new Intl.DateTimeFormat("id-ID", {
              weekday: "short",
              day: "numeric",
              month: "short",
              timeZone: "Asia/Jakarta",
            }).format(new Date(`${date}T12:00:00+07:00`));
      return `<button class="date-btn ${index === activeDate ? "active" : ""}" data-index="${index}" aria-pressed="${index === activeDate}">${label}</button>`;
    })
    .join("");
  picker.querySelectorAll("[data-index]").forEach((button) => {
    button.onclick = () => {
      activeDate = Number(button.dataset.index);
      renderDates();
      renderMovies();
    };
  });
}

function renderMovies() {
  grid.innerHTML = movies
    .map((movie) => {
      const showings = movie.screenings.filter(
        (screening) => dayKey(screening.starts_at) === dates[activeDate],
      );
      const poster = escapeHtml(movie.poster);
      return `<article class="movie-card">
      <div class="poster" role="img" aria-label="Poster ${escapeHtml(movie.title)}" style="background-image:linear-gradient(0deg,#19191e00,#0002),url('${poster}')">
        <span class="rating">${escapeHtml(movie.rating)}</span>
      </div>
      <div class="movie-info">
        <h3>${escapeHtml(movie.title)}</h3>
        <div><span class="genre">${escapeHtml(movie.genre)}</span><span class="duration">${movie.duration} menit</span></div>
        <div class="showtimes" aria-label="Jadwal tayang">
          ${showings.map((screening) => `<button class="time-btn" data-screening="${screening.id}" aria-label="Pilih ${escapeHtml(movie.title)} pukul ${timeLabel(screening.starts_at)}">${timeLabel(screening.starts_at)}</button>`).join("") || '<span class="genre">Tidak ada jadwal untuk tanggal ini.</span>'}
        </div>
      </div>
    </article>`;
    })
    .join("");
  grid.querySelectorAll("[data-screening]").forEach((button) => {
    button.onclick = () => openSeats(Number(button.dataset.screening));
  });
}

async function load() {
  try {
    const meResponse = await fetch("/api/me");
    const meData = await meResponse.json();
    currentUser = meData.user;
    renderAuth();
    const response = await fetch("/api/movies");
    if (!response.ok) throw new Error("Jadwal belum dapat dimuat.");
    movies = await response.json();
    dates = [
      ...new Set(
        movies.flatMap((movie) =>
          movie.screenings.map((showing) => dayKey(showing.starts_at)),
        ),
      ),
    ].slice(0, 3);
    if (!dates.length) {
      grid.innerHTML =
        '<div class="loading">Belum ada jadwal tayang. Silakan cek kembali nanti.</div>';
      return;
    }
    activeDate = Math.min(activeDate, dates.length - 1);
    renderDates();
    renderMovies();
  } catch {
    grid.innerHTML =
      '<div class="loading">Gagal memuat film dan jadwal. Coba muat ulang halaman.</div>';
  }
}

async function openSeats(id) {
  lastTrigger = document.activeElement;
  selected.clear();
  current = id;
  modal.hidden = false;
  document.body.classList.add("modal-open");
  content.innerHTML = '<p class="loading">Memuat peta kursi...</p>';
  try {
    const response = await fetch(`/api/screenings/${id}/seats`);
    const data = await response.json();
    if (!response.ok)
      throw new Error(data.error || "Peta kursi tidak tersedia.");
    content.innerHTML = `<h2 class="modal-title" id="bookingTitle">Pilih kursimu</h2>
      <div class="modal-subtitle">${escapeHtml(data.movie)} · ${escapeHtml(data.screening.cinema)}<br>${dateTimeLabel(data.screening.starts_at)} · ${escapeHtml(data.screening.auditorium)}</div>
      <div class="screen-label">LAYAR</div><div class="screen" aria-hidden="true"></div>
      <div class="seat-grid" aria-label="Peta kursi">${data.rows
        .map(
          (row) =>
            `<div class="seat-row"><span class="row-label" aria-hidden="true">${row.row}</span>${row.seats
              .slice(0, 5)
              .map((seat) => seatButton(seat, row.occupied))
              .join(
                "",
              )}<span class="aisle" aria-hidden="true"></span>${row.seats
              .slice(5)
              .map((seat) => seatButton(seat, row.occupied))
              .join("")}</div>`,
        )
        .join("")}</div>
      <div class="seat-legend"><span><i></i>Tersedia</span><span><i class="selected-i"></i>Pilihanmu</span><span><i class="taken-i"></i>Terisi</span></div>
      <div id="holdForm"></div>`;
    content.querySelectorAll(".seat:not(.occupied)").forEach((button) => {
      button.onclick = () => {
        const seat = button.dataset.seat;
        if (selected.has(seat)) {
          selected.delete(seat);
          button.classList.remove("selected");
          button.setAttribute("aria-pressed", "false");
        } else if (selected.size < 8) {
          selected.add(seat);
          button.classList.add("selected");
          button.setAttribute("aria-pressed", "true");
        }
        renderForm(data.screening.price);
      };
    });
    renderForm(data.screening.price);
    document.querySelector("#closeModal").focus();
  } catch (error) {
    content.innerHTML = `<h2 class="modal-title">Kursi belum tersedia</h2><p class="form-error">${escapeHtml(error.message)}</p>`;
  }
}

function seatButton(code, occupied) {
  const unavailable = occupied.includes(code);
  return `<button type="button" class="seat ${unavailable ? "occupied" : ""}" data-seat="${code}" ${unavailable ? 'disabled aria-label="Kursi ' + code + ' sudah terisi"' : 'aria-label="Pilih kursi ' + code + '" aria-pressed="false"'} title="Kursi ${code}">${code.slice(1)}</button>`;
}

function renderForm(price) {
  const seatsLabel = selected.size
    ? [...selected].join(", ")
    : "Belum ada kursi dipilih";
  if (!currentUser) {
    document.querySelector("#holdForm").innerHTML = `<div class="selection-total"><span><strong>${selected.size} kursi</strong><small>${seatsLabel}</small></span><strong>${money(price * selected.size)}</strong></div><p class="selection-hint">Masuk dengan Google untuk menyimpan pesanan atas namamu.</p><a class="modal-action full login-cta" href="/auth/google">Lanjutkan dengan Google</a>`;
    return;
  }
  document.querySelector("#holdForm").innerHTML =
    `<div class="selection-total"><span><strong>${selected.size} kursi</strong><small>${seatsLabel}</small></span><strong>${money(price * selected.size)}</strong></div>
    <p class="selection-hint">Pilih hingga 8 kursi. Kursi akan ditahan selama 5 menit setelah kamu melanjutkan.</p>
    <div class="signed-in-note">Pesan sebagai <strong>${escapeHtml(currentUser.name)}</strong><small>${escapeHtml(currentUser.email)}</small></div>
    <div class="form-error" id="formError" aria-live="polite"></div>
    <button class="modal-action full" id="holdSeats" ${selected.size ? "" : "disabled"}>${selected.size ? "Tahan kursi & lanjutkan" : "Pilih kursi untuk melanjutkan"}</button>`;
  document.querySelector("#holdSeats").onclick = createBooking;
}

async function createBooking() {
  const button = document.querySelector("#holdSeats");
  const error = document.querySelector("#formError");
  button.disabled = true;
  button.textContent = "Memproses...";
  try {
    const response = await fetch("/api/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        screening_id: current,
        seats: [...selected],
      }),
    });
    const booking = await response.json();
    if (!response.ok) throw new Error(booking.error);
    showHold(booking);
  } catch (exception) {
    error.textContent = exception.message;
    button.disabled = !selected.size;
    button.textContent = "Tahan kursi & lanjutkan";
  }
}

function showHold(booking) {
  clearInterval(countdown);
  const expiresAt = new Date(booking.expires_at);
  content.innerHTML = `<h2 class="modal-title" id="bookingTitle">Konfirmasi pesanan</h2>
    <div class="modal-subtitle">${escapeHtml(booking.movie)}<br>${dateTimeLabel(booking.screening.starts_at)}</div>
    <div class="countdown" id="countdown" aria-live="polite"></div>
    <div class="order-summary"><div><span>Kursi</span><strong>${booking.seats.join(", ")}</strong></div><div><span>Total</span><strong>${money(booking.total)}</strong></div></div>
    <div class="modal-subtitle customer-summary">${escapeHtml(booking.name)} · ${escapeHtml(booking.email)}</div>
    <p class="demo-note">Pembayaran pada versi ini masih simulasi.</p>
    <button class="modal-action" id="pay">Konfirmasi & dapatkan tiket</button><div class="form-error" id="formError" aria-live="polite"></div>`;
  const updateCountdown = () => {
    const seconds = Math.max(0, Math.floor((expiresAt - Date.now()) / 1000));
    document.querySelector("#countdown").textContent =
      `Waktu tersisa ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    if (!seconds) {
      clearInterval(countdown);
      document.querySelector("#pay").disabled = true;
      document.querySelector("#formError").textContent =
        "Waktu penahanan habis. Tutup lalu pilih kursi lagi.";
    }
  };
  updateCountdown();
  countdown = setInterval(updateCountdown, 1000);
  document.querySelector("#pay").onclick = async () => {
    const button = document.querySelector("#pay");
    button.disabled = true;
    button.textContent = "Mengonfirmasi...";
    try {
      const response = await fetch(`/api/bookings/${booking.id}/checkout`, {
        method: "POST",
      });
      const ticket = await response.json();
      if (!response.ok) throw new Error(ticket.error);
      clearInterval(countdown);
      content.innerHTML = `<div class="ticket-success"><div class="check" aria-hidden="true">✓</div>
        <div class="eyebrow muted">PESANAN BERHASIL</div><h2 class="modal-title" id="bookingTitle">Sampai di bioskop!</h2>
        <p>${escapeHtml(ticket.movie)}<br>${dateTimeLabel(ticket.screening.starts_at)}<br>Kursi ${ticket.seats.join(", ")}</p>
        <div class="ticket-code" aria-label="Kode tiket ${ticket.ticket_code}">${ticket.ticket_code}</div>
        <p>Tunjukkan kode ini saat masuk studio.<br><small>Pembayaran demo · ${money(ticket.total)}</small></p>
        <button class="modal-action" onclick="closeModal()">Selesai</button></div>`;
      document.querySelector(".modal-action").focus();
    } catch (exception) {
      document.querySelector("#formError").textContent = exception.message;
      button.disabled = false;
      button.textContent = "Coba konfirmasi lagi";
    }
  };
}

function closeModal() {
  clearInterval(countdown);
  modal.hidden = true;
  document.body.classList.remove("modal-open");
  if (lastTrigger?.isConnected) lastTrigger.focus();
  load();
}

document.querySelector("#closeModal").onclick = closeModal;
modal.onclick = (event) => {
  if (event.target === modal) closeModal();
};
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !modal.hidden) closeModal();
});
load();
