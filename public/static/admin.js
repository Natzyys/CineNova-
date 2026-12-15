const esc = (v) => String(v ?? "").replace(/[&<>"']/g,(c)=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const cash = (v) => new Intl.NumberFormat("id-ID",{style:"currency",currency:"IDR",maximumFractionDigits:0}).format(v);
const when = (v) => new Intl.DateTimeFormat("id-ID",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Jakarta"}).format(new Date(v));
let movies = [];
let screenings = [];

async function api(url, options={}) {
  const response=await fetch(url,options);
  const data=await response.json().catch(()=>({}));
  if(response.status===401) location.href="/auth/google";
  if(response.status===403) location.href="/account";
  if(!response.ok) throw new Error(data.error||"Permintaan gagal.");
  return data;
}
function formObject(form){return Object.fromEntries(new FormData(form).entries());}

async function loadAdmin(){
  try{
    const [me,metrics,movieRows,bookings]=await Promise.all([api("/api/me"),api("/api/admin/overview"),api("/api/admin/movies"),api("/api/admin/bookings")]);
    if(!me.authenticated||me.user.role!=="admin") return location.href="/account";
    document.querySelector("#adminWelcome").textContent=`Selamat datang, ${me.user.name}. Kelola katalog, jadwal, dan pesanan bioskop.`;
    document.querySelector("#authArea").innerHTML=`<span class="user-chip">${me.user.picture?`<img src="${esc(me.user.picture)}" alt="">`:""}<span>${esc(me.user.name)}</span></span><form action="/auth/logout" method="post"><button class="logout-link">Keluar</button></form>`;
    document.querySelector("#metrics").innerHTML=[["Film",metrics.movies],["Jadwal tayang",metrics.screenings],["Pesanan masuk",metrics.bookings],["Terkonfirmasi",metrics.confirmed],["Menunggu konfirmasi",metrics.held]].map(([label,value])=>`<article class="metric-card"><span>${label}</span><strong>${value}</strong></article>`).join("");
    movies=movieRows;
    screenings=movieRows.flatMap((movie)=>movie.screenings.map((s)=>({...s,movie_title:movie.title}))).sort((a,b)=>new Date(a.starts_at)-new Date(b.starts_at));
    renderMovies(); renderScreenings(); renderBookings(bookings);
  }catch(error){document.querySelector("#adminWelcome").textContent=error.message;}
}

function renderMovies(){
  document.querySelector("#movieSelect").innerHTML=movies.map(m=>`<option value="${m.id}">${esc(m.title)}</option>`).join("");
  const list=document.querySelector("#movieList");
  if(!movies.length){list.innerHTML='<div class="empty-state">Belum ada film.</div>';return;}
  list.innerHTML=movies.map(m=>`<article class="portal-item" id="movie-${m.id}"><div class="item-content"><h3>${esc(m.title)}</h3><p>${esc(m.genre)} · ${m.duration} menit · ${esc(m.rating)}</p><p>${m.screenings.length} jadwal terhubung</p></div><div class="item-actions"><button data-edit="${m.id}">Edit film</button><button class="danger" data-delete-movie="${m.id}">Hapus</button></div></article>`).join("");
  list.querySelectorAll("[data-edit]").forEach((button)=>button.onclick=()=>editMovie(Number(button.dataset.edit)));
  list.querySelectorAll("[data-delete-movie]").forEach((button)=>button.onclick=async()=>{if(!confirm("Hapus film ini? Film yang masih memiliki jadwal tidak dapat dihapus."))return;try{await api(`/api/admin/movies/${button.dataset.deleteMovie}`,{method:"DELETE"});await loadAdmin();}catch(e){alert(e.message);}});
}

function editMovie(id){
  const movie=movies.find(m=>m.id===id), card=document.querySelector(`#movie-${id}`);
  card.innerHTML=`<form class="portal-form edit-movie-form"><label>Judul<input name="title" value="${esc(movie.title)}" required></label><label>Genre<input name="genre" value="${esc(movie.genre)}" required></label><label>Durasi<input name="duration" type="number" min="1" value="${movie.duration}" required></label><label>Rating<input name="rating" value="${esc(movie.rating)}" required></label><label class="wide">Poster<input name="poster" value="${esc(movie.poster)}" required></label><label class="wide">Sinopsis<textarea name="synopsis" required>${esc(movie.synopsis)}</textarea></label><button>Simpan perubahan</button><button type="button" data-cancel-edit>Batal</button><div class="portal-message" aria-live="polite"></div></form>`;
  const form=card.querySelector("form");
  form.onsubmit=async(e)=>{e.preventDefault();const msg=form.querySelector(".portal-message");try{await api(`/api/admin/movies/${id}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(formObject(form))});await loadAdmin();}catch(error){msg.textContent=error.message;}};
  card.querySelector("[data-cancel-edit]").onclick=renderMovies;
}

function renderScreenings(){
  const list=document.querySelector("#screeningList");
  if(!screenings.length){list.innerHTML='<div class="empty-state">Belum ada jadwal.</div>';return;}
  list.innerHTML=screenings.map(s=>`<article class="portal-item"><div><h3>${esc(s.movie_title)}</h3><p>${when(s.starts_at)} · ${esc(s.cinema)} · ${esc(s.auditorium)}</p><p>${cash(s.price)}</p></div><div class="item-actions"><button class="danger" data-delete-screening="${s.id}">Hapus jadwal</button></div></article>`).join("");
  list.querySelectorAll("[data-delete-screening]").forEach((button)=>button.onclick=async()=>{if(!confirm("Hapus jadwal ini? Riwayat pesanan melindungi jadwal dari penghapusan."))return;try{await api(`/api/admin/screenings/${button.dataset.deleteScreening}`,{method:"DELETE"});await loadAdmin();}catch(e){alert(e.message);}});
}

function renderBookings(rows){
  const tbody=document.querySelector("#bookingRows");
  if(!rows.length){tbody.innerHTML='<tr><td colspan="6">Belum ada pesanan pelanggan.</td></tr>';return;}
  tbody.innerHTML=rows.map(b=>`<tr><td>${esc(b.name)}<small>${esc(b.email)}</small></td><td>${esc(b.movie)}<small>${when(b.screening.starts_at)} · ${esc(b.screening.cinema)}</small></td><td>${b.seats.map(esc).join(", ")}</td><td><span class="status-pill ${esc(b.status)}">${esc(b.status)}</span></td><td>${cash(b.total)}</td><td>${["held","confirmed"].includes(b.status)?`<button data-cancel-booking="${esc(b.id)}">Batalkan</button>`:""}</td></tr>`).join("");
  tbody.querySelectorAll("[data-cancel-booking]").forEach((button)=>button.onclick=async()=>{if(!confirm("Batalkan pesanan ini dan lepaskan kursi?"))return;try{await api(`/api/admin/bookings/${encodeURIComponent(button.dataset.cancelBooking)}/cancel`,{method:"POST"});await loadAdmin();}catch(e){alert(e.message);}});
}

document.querySelector("#movieForm").onsubmit=async(e)=>{
  e.preventDefault();const msg=document.querySelector("#movieMessage");msg.textContent="Menyimpan...";
  try{await api("/api/admin/movies",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(formObject(e.currentTarget))});e.currentTarget.reset();msg.textContent="Film berhasil ditambahkan.";await loadAdmin();}
  catch(error){msg.textContent=error.message;}
};
document.querySelector("#screeningForm").onsubmit=async(e)=>{
  e.preventDefault();const msg=document.querySelector("#screeningMessage");msg.textContent="Menyimpan...";
  try{await api("/api/admin/screenings",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(formObject(e.currentTarget))});msg.textContent="Jadwal berhasil dibuat.";await loadAdmin();}
  catch(error){msg.textContent=error.message;}
};
loadAdmin();
