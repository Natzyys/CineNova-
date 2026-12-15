const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const idr = (value) => new Intl.NumberFormat("id-ID", {style:"currency",currency:"IDR",maximumFractionDigits:0}).format(value);
const dateLabel = (value) => new Intl.DateTimeFormat("id-ID", {dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Jakarta"}).format(new Date(value));
const statusLabel = {held:"Menunggu konfirmasi",confirmed:"Terkonfirmasi",expired:"Kedaluwarsa",cancelled:"Dibatalkan"};

async function request(url, options={}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) location.href = "/auth/google";
  if (!response.ok) throw new Error(data.error || "Permintaan gagal.");
  return data;
}

async function loadAccount() {
  try {
    const me = await request("/api/me");
    if (!me.authenticated) return location.href = "/auth/google";
    document.querySelector("#welcome").textContent = `Halo, ${me.user.name}. Semua tiket yang dipesan dengan akun ini ada di sini.`;
    document.querySelector("#authArea").innerHTML = `<span class="user-chip">${me.user.picture ? `<img src="${escapeHtml(me.user.picture)}" alt="">` : ""}<span>${escapeHtml(me.user.name)}</span></span><form action="/auth/logout" method="post"><button class="logout-link">Keluar</button></form>`;
    const rows = await request("/api/my/bookings");
    const list = document.querySelector("#bookingList");
    if (!rows.length) return list.innerHTML = '<div class="empty-state">Belum ada pesanan. <a href="/">Cari film yang sedang tayang →</a></div>';
    list.innerHTML = rows.map((b) => `<article class="portal-item"><div><h3>${escapeHtml(b.movie)}</h3><p>${dateLabel(b.screening.starts_at)} · ${escapeHtml(b.screening.cinema)} · ${escapeHtml(b.screening.auditorium)}</p><p>Kursi ${b.seats.map(escapeHtml).join(", ")} · ${idr(b.total)}</p><p>Kode tiket: <strong>${b.status === "confirmed" ? escapeHtml(b.id.slice(0,8).toUpperCase()) : "Belum diterbitkan"}</strong></p></div><div class="item-actions"><span class="status-pill ${escapeHtml(b.status)}">${statusLabel[b.status] || escapeHtml(b.status)}</span>${b.status === "held" ? `<button class="danger" data-cancel="${escapeHtml(b.id)}">Batalkan</button>` : ""}</div></article>`).join("");
    list.querySelectorAll("[data-cancel]").forEach((button) => button.onclick = async () => {
      if (!confirm("Batalkan penahanan kursi ini?")) return;
      try { await request(`/api/bookings/${encodeURIComponent(button.dataset.cancel)}/cancel`, {method:"POST"}); loadAccount(); }
      catch (error) { alert(error.message); }
    });
  } catch (error) {
    document.querySelector("#bookingList").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  }
}
loadAccount();
