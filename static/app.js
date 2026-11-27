const state = { view: "all", items: [], user: null };

const itemGrid = document.querySelector("#itemGrid");
const searchInput = document.querySelector("#searchInput");
const categoryFilter = document.querySelector("#categoryFilter");
const reportDialog = document.querySelector("#reportDialog");
const detailDialog = document.querySelector("#detailDialog");

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", "\"": "&quot;" })[char]);
}

function formatDate(value) {
  if (!value) return "Unknown date";
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value + "T12:00:00"));
}

async function loadItems() {
  const params = new URLSearchParams();
  if (searchInput.value.trim()) params.set("search", searchInput.value.trim());
  if (categoryFilter.value) params.set("category", categoryFilter.value);
  if (state.view !== "all") params.set("status", state.view);

  const response = await fetch(`/api/items?${params}`);
  const data = await response.json();
  state.items = data.items || [];
  renderItems();
  updateStats();
}

async function updateStats() {
  const response = await fetch("/api/items");
  const data = await response.json();
  const items = data.items || [];
  document.querySelector("#lostCount").textContent = items.filter(item => item.status === "lost").length;
  document.querySelector("#foundCount").textContent = items.filter(item => item.status === "found").length;
  document.querySelector("#resolvedCount").textContent = items.filter(item => item.status === "resolved").length;
}

function renderItems() {
  document.querySelector("#resultCount").textContent = `${state.items.length} ${state.items.length === 1 ? "result" : "results"}`;
  document.querySelector("#sectionTitle").textContent = state.view === "all" ? "Recent reports" : `${state.view[0].toUpperCase()}${state.view.slice(1)} items`;

  if (!state.items.length) {
    itemGrid.innerHTML = '<div class="empty"><strong>No items found</strong><br><span>Try another search or report a new item.</span></div>';
    return;
  }

  itemGrid.innerHTML = state.items.map(item => `
    <article class="item-card">
      <div class="item-image">
        ${item.image_url ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" onerror="this.remove(); this.nextElementSibling.style.display='grid'">` : ""}
        <svg class="placeholder" style="${item.image_url ? "display:none" : ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm0 2v10h16V7H4Zm3 8 3-3 2 2 3-4 4 5H7Zm11-6a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0Z"/></svg>
        <span class="status-badge ${escapeHtml(item.status)}">${escapeHtml(item.status)}</span>
      </div>
      <div class="card-body">
        <div class="card-meta"><span>${escapeHtml(item.category)}</span><span>${formatDate(item.date_reported)}</span></div>
        <h3>${escapeHtml(item.title)}</h3>
        <p>${escapeHtml(item.description)}</p>
        <div class="card-footer">
          <span class="location"><svg viewBox="0 0 24 24"><path d="M12 2a7 7 0 0 0-7 7c0 5.25 7 13 7 13s7-7.75 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 12 6a2.5 2.5 0 0 1 0 5.5Z"/></svg>${escapeHtml(item.location)}</span>
          <button class="text-button" data-detail="${item.id}">View details</button>
        </div>
      </div>
    </article>
  `).join("");
}

function showToast(message) {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 2600);
}

async function openDetails(id) {
  const response = await fetch(`/api/items/${id}`);
  if (!response.ok) return;
  const data = await response.json();
  const item = data.item;
  document.querySelector("#detailContent").innerHTML = `
    <div class="detail-layout">
      <div class="detail-image">
        ${item.image_url ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}">` : '<svg class="placeholder" style="width:58px;margin:180px auto;display:block" viewBox="0 0 24 24"><path d="M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm0 2v10h16V7H4Z"/></svg>'}
      </div>
      <div class="detail-info">
        <button type="button" class="icon-button" data-close="detailDialog" aria-label="Close" style="float:right">×</button>
        <span class="status-badge ${escapeHtml(item.status)}">${escapeHtml(item.status)}</span>
        <h2>${escapeHtml(item.title)}</h2>
        <p class="description">${escapeHtml(item.description)}</p>
        <div class="detail-meta">
          <div><small>Category</small><strong>${escapeHtml(item.category)}</strong></div>
          <div><small>Date</small><strong>${formatDate(item.date_reported)}</strong></div>
          <div><small>Location</small><strong>${escapeHtml(item.location)}</strong></div>
          <div><small>Reported by</small><strong>${escapeHtml(item.reporter_name)}</strong></div>
        </div>
        ${item.status !== "resolved" ? (state.user ? `
          <form class="claim-form" id="claimForm">
            <h3>Submit a claim</h3>
            <input name="claimant_name" required placeholder="Your full name">
            <input name="claimant_contact" required placeholder="Email or phone">
            <textarea name="proof_description" required rows="2" placeholder="Describe proof of ownership"></textarea>
            <button class="primary-button" type="submit">Submit claim</button>
          </form>` : `<div class="claim-form"><h3>Submit a claim</h3><button class="primary-button" type="button" id="detailLogin">Log in to claim</button></div>`) : '<p><strong>This item has been resolved.</strong></p>'}
      </div>
    </div>
  `;
  detailDialog.showModal();

}

async function loadAuth() {
  const response = await fetch("/api/auth/me");
  const data = await response.json();
  state.user = data.authenticated ? data.user : null;
  const loginButton = document.querySelector("#openLogin");
  const adminButton = document.querySelector("#openAdmin");
  if (state.user) {
    loginButton.textContent = "Log out";
    adminButton.hidden = state.user.role !== "admin";
  } else {
    loginButton.textContent = "Log in";
    adminButton.hidden = true;
  }
}

document.querySelector("#openLogin").addEventListener("click", async () => {
  if (state.user) {
    await fetch("/api/auth/logout", { method: "POST" });
    state.user = null;
    await loadAuth();
    showToast("Logged out successfully");
    return;
  }
  document.querySelector("#loginDialog").showModal();
});

document.querySelector("#loginForm").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  const response = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!response.ok) { const error = await response.json(); showToast(error.error || "Login failed"); return; }
  const result = await response.json();
  state.user = result.user;
  document.querySelector("#loginDialog").close();
  form.reset();
  await loadAuth();
  showToast(`Welcome, ${result.user.name}`);
});

document.querySelector("#openRegister").addEventListener("click", () => {
  document.querySelector("#loginDialog").close();
  document.querySelector("#registerDialog").showModal();
});

document.querySelector("#registerForm").addEventListener("submit", async event => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.currentTarget));
  if (data.password !== data.confirm_password) {
    showToast("Passwords do not match");
    return;
  }
  delete data.confirm_password;
  const response = await fetch("/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  const result = await response.json();
  if (!response.ok) { showToast(result.error || "Registration failed"); return; }
  document.querySelector("#registerDialog").close();
  event.currentTarget.reset();
  showToast("Account created. Please log in.");
  document.querySelector("#loginDialog").showModal();
});

document.querySelectorAll(".role-tab").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll(".role-tab").forEach(tab => tab.classList.remove("active"));
  button.classList.add("active");
  const email = document.querySelector("#loginForm [name='email']");
  const password = document.querySelector("#loginForm [name='password']");
  if (button.dataset.role === "admin") {
    email.placeholder = "admin@sai.edu";
    password.placeholder = "Admin password";
  } else {
    email.placeholder = "student@sai.edu";
    password.placeholder = "Password";
  }
}));

document.querySelector("#openReport").addEventListener("click", () => {
  if (!state.user) {
    document.querySelector("#loginDialog").showModal();
    showToast("Please log in to report an item");
    return;
  }
  document.querySelector("[name='date_reported']").value = new Date().toISOString().slice(0, 10);
  reportDialog.showModal();
});

document.querySelector("#reportForm").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  const imageFile = document.querySelector("#imageUpload").files[0];
  if (imageFile) {
    const uploadData = new FormData();
    uploadData.append("image", imageFile);
    const uploadResponse = await fetch("/api/items/upload", { method: "POST", body: uploadData });
    if (!uploadResponse.ok) { const error = await uploadResponse.json(); showToast(error.error || "Could not upload image"); return; }
    const uploadResult = await uploadResponse.json();
    data.image_url = uploadResult.image_url;
  }
  const response = await fetch("/api/items", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!response.ok) { const error = await response.json(); showToast(error.error || "Could not submit report"); return; }
  reportDialog.close();
  form.reset();
  showToast("Item reported successfully");
  await loadItems();
});

document.querySelectorAll("[data-close]").forEach(button => button.addEventListener("click", () => document.querySelector(`#${button.dataset.close}`).close()));
document.querySelectorAll(".nav-link").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll(".nav-link").forEach(link => link.classList.remove("active"));
  button.classList.add("active");
  state.view = button.dataset.view;
  loadItems();
}));

searchInput.addEventListener("input", debounce(loadItems, 250));
categoryFilter.addEventListener("change", loadItems);
itemGrid.addEventListener("click", event => {
  const button = event.target.closest("[data-detail]");
  if (button) openDetails(button.dataset.detail);
});

document.querySelector("#detailContent").addEventListener("click", event => {
  const close = event.target.closest("[data-close]");
  if (close) document.querySelector(`#${close.dataset.close}`).close();
});

document.querySelector("#detailContent").addEventListener("submit", async event => {
  if (event.target.id !== "claimForm") return;
  event.preventDefault();
  const itemId = document.querySelector("#detailContent").dataset.itemId;
  const data = Object.fromEntries(new FormData(event.target));
  const response = await fetch(`/api/items/${itemId}/claims`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!response.ok) { const error = await response.json(); showToast(error.error || "Could not submit claim"); return; }
  detailDialog.close();
  showToast("Claim submitted successfully");
});

function debounce(callback, delay) {
  let timer;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => callback(...args), delay); };
}

const originalOpenDetails = openDetails;
openDetails = async function(id) {
  await originalOpenDetails(id);
  document.querySelector("#detailContent").dataset.itemId = id;
  const detailLogin = document.querySelector("#detailLogin");
  if (detailLogin) detailLogin.addEventListener("click", () => document.querySelector("#loginDialog").showModal());
};

async function openAdminDashboard() {
  const response = await fetch("/api/admin/overview");
  if (!response.ok) return;
  const data = await response.json();
  document.querySelector("#adminContent").innerHTML = `
    <button type="button" class="icon-button" data-close="adminDialog" aria-label="Close" style="float:right">×</button>
    <p class="eyebrow">ADMINISTRATION</p><h2>Portal dashboard</h2>
    <div class="stats"><div><strong>${data.items.length}</strong><span>Reports</span></div><div><strong>${data.claims.length}</strong><span>Claims</span></div><div><strong>${data.users.length}</strong><span>Accounts</span></div></div>
    <section class="admin-section"><h3>Claims</h3>
      <table class="admin-table"><thead><tr><th>Item</th><th>Claimant</th><th>Status</th><th>Action</th></tr></thead><tbody>
      ${data.claims.map(claim => `<tr><td>${escapeHtml(claim.item_title)}</td><td>${escapeHtml(claim.claimant_name)}</td><td>${escapeHtml(claim.status)}</td><td><div class="admin-actions"><button class="approve" data-claim="${claim.id}" data-status="approved">Approve</button><button class="reject" data-claim="${claim.id}" data-status="rejected">Reject</button></div></td></tr>`).join("") || '<tr><td colspan="4">No claims submitted</td></tr>'}
      </tbody></table>
    </section>
    <section class="admin-section"><h3>Reports</h3>
      <table class="admin-table"><thead><tr><th>Item</th><th>Status</th><th>Action</th></tr></thead><tbody>
      ${data.items.map(item => `<tr><td>${escapeHtml(item.title)}</td><td>${escapeHtml(item.status)}</td><td><div class="admin-actions"><button data-resolve="${item.id}">Resolve</button><button data-delete="${item.id}">Delete</button></div></td></tr>`).join("")}
      </tbody></table>
    </section>`;
  document.querySelector("#adminDialog").showModal();
}

document.querySelector("#openAdmin").addEventListener("click", openAdminDashboard);

document.querySelector("#adminContent").addEventListener("click", async event => {
  const close = event.target.closest("[data-close]");
  if (close) document.querySelector(`#${close.dataset.close}`).close();
  const claimButton = event.target.closest("[data-claim]");
  if (claimButton) {
    await fetch(`/api/claims/${claimButton.dataset.claim}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: claimButton.dataset.status }) });
    showToast(`Claim ${claimButton.dataset.status}`);
    await openAdminDashboard();
  }
  const resolveButton = event.target.closest("[data-resolve]");
  if (resolveButton) {
    await fetch(`/api/items/${resolveButton.dataset.resolve}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: "resolved" }) });
    showToast("Item resolved");
    await loadItems();
    await openAdminDashboard();
  }
  const deleteButton = event.target.closest("[data-delete]");
  if (deleteButton && confirm("Delete this item permanently?")) {
    await fetch(`/api/items/${deleteButton.dataset.delete}`, { method: "DELETE" });
    showToast("Item deleted");
    await loadItems();
    await openAdminDashboard();
  }
});

loadAuth();
loadItems();
