let csrfToken = "";
let currentUser = null;
let categoriesCache = [];
let transactionCache = [];
let budgetCache = [];
let editingTransactionId = null;
let editingCategoryId = null;
let editingBudgetId = null;
let toastTimer = null;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

function money(value) {
    return new Intl.NumberFormat("id-ID", {
        style: "currency", currency: "IDR", maximumFractionDigits: 0
    }).format(Number(value || 0));
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
    })[char]);
}

function showToast(message, isError = false) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.className = "toast show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.className = "toast", 2800);
}

function localDateString() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}
function currentMonth() { return localDateString().slice(0, 7); }

async function refreshCsrf() {
    const response = await fetch("/api/auth/csrf", { credentials: "same-origin" });
    const data = await response.json();
    csrfToken = data.token;
}

async function api(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = { ...(options.headers || {}) };
    if (options.body && typeof options.body !== "string") {
        headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(options.body);
    }
    if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && csrfToken) {
        headers["X-CSRF-TOKEN"] = csrfToken;
    }
    const response = await fetch(path, { ...options, method, headers, credentials: "same-origin" });
    let data = null;
    const text = await response.text();
    if (text) {
        try { data = JSON.parse(text); } catch { data = { message: text }; }
    }
    if (!response.ok) {
        const message = data?.message || `Request gagal (${response.status}).`;
        if (response.status === 401) {
            showAuth();
            try { await refreshCsrf(); } catch { /* halaman login tetap dapat ditampilkan */ }
        }
        throw new Error(message);
    }
    return data;
}

function showAuth() {
    currentUser = null;
    $("#appView").hidden = true;
    $("#authView").hidden = false;
    $("#loginPanel").hidden = false;
    $("#registerPanel").hidden = true;
}

function showApp() {
    $("#authView").hidden = true;
    $("#appView").hidden = false;
    $("#userName").textContent = currentUser.fullName;
    $("#userAvatar").textContent = currentUser.fullName.trim().charAt(0).toUpperCase();
    $("#profileName").value = currentUser.fullName;
    $("#profileEmail").value = currentUser.email;
}

function formatDate(value) {
    if (!value) return "-";
    return new Intl.DateTimeFormat("id-ID", { day: "2-digit", month: "short", year: "numeric" })
        .format(new Date(value + "T00:00:00"));
}
function typeLabel(type) { return type === "income" ? "Pemasukan" : "Pengeluaran"; }
function typePill(type) {
    return `<span class="type-pill ${type === "income" ? "type-income" : "type-expense"}">${typeLabel(type)}</span>`;
}
function openModal(id) { $("#" + id).hidden = false; }
function closeModal(id) { $("#" + id).hidden = true; }

function categoryOptions(type, selectedId = "") {
    return categoriesCache.filter(item => !type || item.type === type)
        .map(item => `<option value="${item.id}" ${item.id === selectedId ? "selected" : ""}>${escapeHtml(item.name)}</option>`)
        .join("");
}

async function enterApp(user) {
    currentUser = user;
    showApp();
    await loadCategories();
    await loadPage("dashboard");
}

async function loadPage(page) {
    const titles = {
        dashboard: "Beranda", transactions: "Pencatatan Uang", categories: "Kategori",
        budgets: "Anggaran", reports: "Laporan", profile: "Profil"
    };
    $$(".page").forEach(section => section.hidden = section.id !== `page-${page}`);
    $$(".nav-link[data-page]").forEach(button => button.classList.toggle("active", button.dataset.page === page));
    $("#topbarTitle").textContent = titles[page] || "FinTrack";
    $("#sidebar").classList.remove("open");
    try {
        if (page === "dashboard") await loadDashboard();
        if (page === "transactions") await loadTransactions();
        if (page === "categories") await renderCategories();
        if (page === "budgets") await loadBudgets();
        if (page === "reports") await loadReports();
        if (page === "profile") {
            $("#profileName").value = currentUser.fullName;
            $("#profileEmail").value = currentUser.email;
        }
    } catch (error) { showToast(error.message, true); }
}

async function loadCategories() { categoriesCache = await api("/api/categories"); }

async function loadDashboard() {
    const data = await api("/api/dashboard/summary");
    $("#totalBalance").textContent = money(data.totalBalance);
    $("#monthlyIncome").textContent = money(data.monthlyIncome);
    $("#monthlyExpenses").textContent = money(data.monthlyExpenses);
    $("#monthlyNet").textContent = money(data.monthlyNet);
    $("#currentMonthLabel").textContent = new Intl.DateTimeFormat("id-ID", { month: "long", year: "numeric" }).format(new Date());
    const max = Math.max(Number(data.monthlyIncome), Number(data.monthlyExpenses), 1);
    $("#incomeBar").style.width = `${Math.max(2, Number(data.monthlyIncome) / max * 100)}%`;
    $("#expenseBar").style.width = `${Math.max(2, Number(data.monthlyExpenses) / max * 100)}%`;
    $("#incomeBarValue").textContent = money(data.monthlyIncome);
    $("#expenseBarValue").textContent = money(data.monthlyExpenses);

    const recent = data.recentTransactions || [];
    $("#recentTransactions").innerHTML = recent.length ? recent.map(item => `
        <tr><td><strong>${escapeHtml(item.description)}</strong></td><td>${escapeHtml(item.categoryName)}</td>
        <td>${formatDate(item.date)}</td><td>${typePill(item.type)}</td>
        <td class="align-right ${item.type === "income" ? "amount-income" : "amount-expense"}">${item.type === "income" ? "+" : "-"}${money(item.amount)}</td></tr>
    `).join("") : `<tr><td colspan="5" class="empty-cell">Belum ada transaksi. Tambahkan transaksi pertamamu.</td></tr>`;

    const budgets = data.budgetOverview || [];
    $("#dashboardBudgets").innerHTML = budgets.length ? budgets.slice(0, 4).map(item => `
        <div class="budget-mini-item"><div class="mini-head"><strong>${escapeHtml(item.categoryName)}</strong><span>${money(item.spent)} / ${money(item.amountLimit)}</span></div>
        <div class="progress-track"><div class="progress-fill ${item.progressPercent > 100 ? "over" : ""}" style="width:${Math.min(item.progressPercent, 100)}%"></div></div></div>
    `).join("") : `<div class="empty-state">Belum ada anggaran untuk bulan ini.</div>`;
}

async function loadTransactions() {
    await loadCategories();
    const params = new URLSearchParams();
    const search = $("#transactionSearch").value.trim();
    const type = $("#transactionTypeFilter").value;
    if (search) params.set("search", search);
    if (type !== "all") params.set("type", type);
    transactionCache = await api("/api/transactions?" + params.toString());
    $("#transactionRows").innerHTML = transactionCache.length ? transactionCache.map(item => `
        <tr><td><strong>${escapeHtml(item.description)}</strong></td><td>${escapeHtml(item.categoryName)}</td>
        <td>${formatDate(item.date)}</td><td>${typePill(item.type)}</td>
        <td class="align-right ${item.type === "income" ? "amount-income" : "amount-expense"}">${item.type === "income" ? "+" : "-"}${money(item.amount)}</td>
        <td><div class="action-buttons"><button class="small-action" data-edit-transaction="${item.id}">Edit</button><button class="small-action delete" data-delete-transaction="${item.id}">Hapus</button></div></td></tr>
    `).join("") : `<tr><td colspan="6" class="empty-cell">Belum ada transaksi yang cocok.</td></tr>`;
}

async function renderCategories() {
    await loadCategories();
    const income = categoriesCache.filter(item => item.type === "income");
    const expense = categoriesCache.filter(item => item.type === "expense");
    $("#incomeCategoryCount").textContent = income.length;
    $("#expenseCategoryCount").textContent = expense.length;
    const render = items => items.length ? items.map(item => `
        <div class="category-item"><div><strong>${escapeHtml(item.name)}</strong><small>${item.type === "income" ? "Kategori pemasukan" : "Kategori pengeluaran"}</small></div>
        <div class="action-buttons"><button class="small-action" data-edit-category="${item.id}">Edit</button><button class="small-action delete" data-delete-category="${item.id}">Hapus</button></div></div>
    `).join("") : `<div class="empty-state">Belum ada kategori.</div>`;
    $("#incomeCategories").innerHTML = render(income);
    $("#expenseCategories").innerHTML = render(expense);
}

async function loadBudgets() {
    if (!$("#budgetMonth").value) $("#budgetMonth").value = currentMonth();
    budgetCache = await api("/api/budgets?month=" + encodeURIComponent($("#budgetMonth").value));
    $("#budgetList").innerHTML = budgetCache.length ? budgetCache.map(item => `
        <div class="budget-item"><div class="budget-item-top"><div><strong>${escapeHtml(item.categoryName)}</strong><small>Periode ${escapeHtml(item.month)}</small></div>
        <div class="budget-amount">${money(item.spent)}<small> / ${money(item.amountLimit)}</small></div></div>
        <div class="progress-track"><div class="progress-fill ${item.progressPercent > 100 ? "over" : ""}" style="width:${Math.min(item.progressPercent, 100)}%"></div></div>
        <div class="budget-foot"><span>${item.progressPercent}% digunakan</span><span>${money(Math.max(0, Number(item.amountLimit) - Number(item.spent)))} tersisa</span></div>
        <div class="action-buttons" style="margin-top:12px"><button class="small-action" data-edit-budget="${item.id}">Edit</button><button class="small-action delete" data-delete-budget="${item.id}">Hapus</button></div></div>
    `).join("") : `<div class="empty-state">Belum ada anggaran pada bulan ini.</div>`;
}

async function loadReports() {
    if (!$("#reportMonth").value) $("#reportMonth").value = currentMonth();
    const items = await api("/api/reports/expenses?month=" + encodeURIComponent($("#reportMonth").value));
    $("#reportList").innerHTML = items.length ? items.map(item => `
        <div class="report-item"><strong>${escapeHtml(item.categoryName)}</strong><div class="report-track"><div class="report-fill" style="width:${Math.max(item.percentage, 1)}%"></div></div>
        <div class="report-value">${money(item.amount)} · ${item.percentage}%</div></div>
    `).join("") : `<div class="empty-state">Belum ada pengeluaran pada periode ini.</div>`;
}

function openTransactionModal(item = null) {
    editingTransactionId = item?.id || null;
    $("#transactionModalTitle").textContent = item ? "Edit Transaksi" : "Tambah Transaksi";
    $("#transactionType").value = item?.type || "expense";
    $("#transactionCategory").innerHTML = categoryOptions($("#transactionType").value, item?.categoryId || "");
    $("#transactionDescription").value = item?.description || "";
    $("#transactionAmount").value = item?.amount || "";
    $("#transactionDate").value = item?.date || localDateString();
    openModal("transactionModal");
}
function openCategoryModal(item = null) {
    editingCategoryId = item?.id || null;
    $("#categoryModalTitle").textContent = item ? "Edit Kategori" : "Tambah Kategori";
    $("#categoryName").value = item?.name || "";
    $("#categoryType").value = item?.type || "expense";
    openModal("categoryModal");
}
function openBudgetModal(item = null) {
    editingBudgetId = item?.id || null;
    $("#budgetModalTitle").textContent = item ? "Edit Anggaran" : "Tambah Anggaran";
    $("#budgetCategory").innerHTML = categoryOptions("expense", item?.categoryId || "");
    $("#budgetAmount").value = item?.amountLimit || "";
    $("#budgetPeriod").value = item?.month || $("#budgetMonth").value || currentMonth();
    openModal("budgetModal");
}

async function deleteWithConfirm(message, action) {
    if (!confirm(message)) return;
    try {
        await action();
        showToast("Data berhasil diperbarui.");
        await loadPage(document.querySelector(".nav-link.active")?.dataset.page || "dashboard");
    } catch (error) { showToast(error.message, true); }
}

$("#showRegister").addEventListener("click", () => { $("#loginPanel").hidden = true; $("#registerPanel").hidden = false; });
$("#showLogin").addEventListener("click", () => { $("#registerPanel").hidden = true; $("#loginPanel").hidden = false; });

$("#loginForm").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const user = await api("/api/auth/login", { method: "POST", body: { email: $("#loginEmail").value, password: $("#loginPassword").value } });
        await refreshCsrf();
        await enterApp(user);
        $("#loginForm").reset();
        showToast("Berhasil login. Selamat datang!");
    } catch (error) { showToast(error.message, true); }
});

$("#registerForm").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const user = await api("/api/auth/register", { method: "POST", body: {
            fullName: $("#registerName").value, email: $("#registerEmail").value, password: $("#registerPassword").value
        }});
        await refreshCsrf();
        await enterApp(user);
        $("#registerForm").reset();
        showToast("Akun berhasil dibuat.");
    } catch (error) { showToast(error.message, true); }
});

$("#logoutButton").addEventListener("click", async () => {
    try {
        await api("/api/auth/logout", { method: "POST" });
        await refreshCsrf();
        showAuth();
        showToast("Kamu sudah logout.");
    } catch (error) { showToast(error.message, true); }
});

$$(".nav-link[data-page]").forEach(button => button.addEventListener("click", () => loadPage(button.dataset.page)));
$$("[data-goto]").forEach(button => button.addEventListener("click", () => loadPage(button.dataset.goto)));
$("#mobileMenu").addEventListener("click", () => $("#sidebar").classList.toggle("open"));

$("#addTransactionButton").addEventListener("click", () => openTransactionModal());
$("#transactionType").addEventListener("change", () => { $("#transactionCategory").innerHTML = categoryOptions($("#transactionType").value); });
$("#transactionSearch").addEventListener("input", () => {
    clearTimeout(window.transactionSearchTimer);
    window.transactionSearchTimer = setTimeout(() => loadTransactions().catch(error => showToast(error.message, true)), 250);
});
$("#transactionTypeFilter").addEventListener("change", () => loadTransactions().catch(error => showToast(error.message, true)));

$("#transactionForm").addEventListener("submit", async event => {
    event.preventDefault();
    const body = {
        type: $("#transactionType").value, categoryId: $("#transactionCategory").value,
        description: $("#transactionDescription").value.trim(), amount: Number($("#transactionAmount").value),
        date: $("#transactionDate").value
    };
    try {
        await api(editingTransactionId ? `/api/transactions/${editingTransactionId}` : "/api/transactions", {
            method: editingTransactionId ? "PUT" : "POST", body
        });
        closeModal("transactionModal");
        showToast("Transaksi berhasil disimpan.");
        await loadPage("transactions");
    } catch (error) { showToast(error.message, true); }
});

$("#addCategoryButton").addEventListener("click", () => openCategoryModal());
$("#categoryForm").addEventListener("submit", async event => {
    event.preventDefault();
    const body = { name: $("#categoryName").value.trim(), type: $("#categoryType").value };
    try {
        await api(editingCategoryId ? `/api/categories/${editingCategoryId}` : "/api/categories", {
            method: editingCategoryId ? "PUT" : "POST", body
        });
        closeModal("categoryModal");
        showToast("Kategori berhasil disimpan.");
        await loadPage("categories");
    } catch (error) { showToast(error.message, true); }
});

$("#addBudgetButton").addEventListener("click", () => openBudgetModal());
$("#budgetMonth").addEventListener("change", () => loadBudgets().catch(error => showToast(error.message, true)));
$("#budgetForm").addEventListener("submit", async event => {
    event.preventDefault();
    const body = { categoryId: $("#budgetCategory").value, amountLimit: Number($("#budgetAmount").value), month: $("#budgetPeriod").value };
    try {
        await api(editingBudgetId ? `/api/budgets/${editingBudgetId}` : "/api/budgets", {
            method: editingBudgetId ? "PUT" : "POST", body
        });
        closeModal("budgetModal");
        $("#budgetMonth").value = body.month;
        showToast("Anggaran berhasil disimpan.");
        await loadPage("budgets");
    } catch (error) { showToast(error.message, true); }
});

$("#reportMonth").addEventListener("change", () => loadReports().catch(error => showToast(error.message, true)));
$("#profileForm").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        currentUser = await api("/api/profile", { method: "PUT", body: {
            fullName: $("#profileName").value.trim(), email: $("#profileEmail").value.trim()
        }});
        showApp();
        showToast("Profil berhasil diperbarui.");
    } catch (error) { showToast(error.message, true); }
});

document.addEventListener("click", async event => {
    const closeButton = event.target.closest("[data-close]");
    if (closeButton) closeModal(closeButton.dataset.close);

    const editTransaction = event.target.closest("[data-edit-transaction]");
    if (editTransaction) {
        const item = transactionCache.find(row => row.id === editTransaction.dataset.editTransaction);
        if (item) openTransactionModal(item);
    }
    const deleteTransaction = event.target.closest("[data-delete-transaction]");
    if (deleteTransaction) {
        const id = deleteTransaction.dataset.deleteTransaction;
        await deleteWithConfirm("Hapus transaksi ini?", () => api(`/api/transactions/${id}`, { method: "DELETE" }));
    }
    const editCategory = event.target.closest("[data-edit-category]");
    if (editCategory) {
        const item = categoriesCache.find(row => row.id === editCategory.dataset.editCategory);
        if (item) openCategoryModal(item);
    }
    const deleteCategory = event.target.closest("[data-delete-category]");
    if (deleteCategory) {
        const id = deleteCategory.dataset.deleteCategory;
        await deleteWithConfirm("Hapus kategori ini?", () => api(`/api/categories/${id}`, { method: "DELETE" }));
    }
    const editBudget = event.target.closest("[data-edit-budget]");
    if (editBudget) {
        const item = budgetCache.find(row => row.id === editBudget.dataset.editBudget);
        if (item) openBudgetModal(item);
    }
    const deleteBudget = event.target.closest("[data-delete-budget]");
    if (deleteBudget) {
        const id = deleteBudget.dataset.deleteBudget;
        await deleteWithConfirm("Hapus anggaran ini?", () => api(`/api/budgets/${id}`, { method: "DELETE" }));
    }
});

["transactionModal", "categoryModal", "budgetModal"].forEach(id => {
    $("#" + id).addEventListener("click", event => { if (event.target.id === id) closeModal(id); });
});

async function startApp() {
    try {
        await refreshCsrf();
        const user = await api("/api/auth/me");
        await refreshCsrf();
        await enterApp(user);
    } catch { showAuth(); }
}
startApp();
