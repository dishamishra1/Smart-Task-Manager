const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let registering = false, editingId = null, tasks = [], timer;

async function api(path, method = "GET", body) {
  const res = await fetch("/api" + path, {
    method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.error || "Request failed"), { status: res.status });
  return data;
}

function showApp(name) {
  $("#auth").hidden = true; $("#app").hidden = false; $("#who").textContent = name;
  refresh();
}
function showAuth() { $("#auth").hidden = false; $("#app").hidden = true; }

$("#toggle").onclick = (e) => {
  e.preventDefault(); registering = !registering;
  $("#name").hidden = !registering;
  $("#name").required = registering;
  $("#authBtn").textContent = registering ? "Create account" : "Log in";
  $("#toggle").textContent = registering ? "Have an account? Log in" : "New here? Create an account";
};

$("#authForm").onsubmit = async (e) => {
  e.preventDefault(); $("#authMsg").textContent = "";
  try {
    const d = await api(registering ? "/auth/register" : "/auth/login", "POST",
      { name: $("#name").value, email: $("#email").value, password: $("#password").value });
    $("#authForm").reset(); showApp(d.name);
  } catch (err) { $("#authMsg").textContent = err.message; }
};

$("#logout").onclick = async () => { await api("/auth/logout", "POST"); showAuth(); };

function filters() {
  const p = new URLSearchParams();
  [["search", "#search"], ["status", "#fStatus"], ["priority", "#fPriority"], ["category", "#fCategory"]]
    .forEach(([k, id]) => $(id).value.trim() && p.set(k, $(id).value.trim()));
  return p.toString();
}

async function refresh() {
  try {
    const [s, list] = await Promise.all([api("/dashboard/stats"), api("/tasks?" + filters())]);
    tasks = list;
    $("#stats").innerHTML = [["Total", s.total], ["Pending", s.pending], ["In progress", s.in_progress],
      ["Completed", s.completed], ["Overdue", s.overdue, s.overdue ? "alert" : ""], ["Done", s.completion_rate + "%"]]
      .map(([l, v, c]) => `<div class="stat ${c || ""}"><b>${v}</b><span>${l}</span></div>`).join("");
    $("#cats").innerHTML = [...new Set(list.map((t) => t.category))].map((c) => `<option value="${esc(c)}">`).join("");
    $("#list").innerHTML = list.length ? list.map(row).join("") : '<li class="empty">No tasks match. Add one above.</li>';
  } catch (err) { if (err.status === 401) showAuth(); }
}

function row(t) {
  const opts = ["Pending", "In Progress", "Completed"].map((s) => `<option ${s === t.status ? "selected" : ""}>${s}</option>`).join("");
  return `<li class="task ${t.overdue ? "overdue" : ""} ${t.status === "Completed" ? "done" : ""}">
    <div><strong>${esc(t.title)}</strong>
      <div class="meta"><span class="tag p-${t.priority}">${t.priority}</span> ${esc(t.category)}
      ${t.deadline ? " · due " + t.deadline : ""}${t.overdue ? ' · <b class="late">Overdue</b>' : ""}</div>
      ${t.description ? `<div class="muted">${esc(t.description)}</div>` : ""}</div>
    <div class="actions"><select data-id="${t.id}" aria-label="Change status">${opts}</select>
      <button class="ghost" data-edit="${t.id}">Edit</button><button class="ghost danger" data-del="${t.id}">Delete</button></div></li>`;
}

$("#list").onchange = async (e) => {
  if (e.target.dataset.id) { await api("/tasks/" + e.target.dataset.id, "PATCH", { status: e.target.value }); refresh(); }
};
$("#list").onclick = async (e) => {
  const { edit, del } = e.target.dataset;
  if (del && confirm("Delete this task?")) { await api("/tasks/" + del, "DELETE"); refresh(); }
  if (edit) {
    const t = tasks.find((x) => x.id == edit); editingId = t.id;
    ["title", "description", "category", "priority", "status", "deadline"].forEach((k) => ($("#" + k).value = t[k] || ""));
    $("#saveBtn").textContent = "Save changes"; $("#cancelBtn").hidden = false; $("#title").focus();
  }
};

function resetForm() { editingId = null; $("#taskForm").reset(); $("#saveBtn").textContent = "Add task"; $("#cancelBtn").hidden = true; }
$("#cancelBtn").onclick = resetForm;

$("#taskForm").onsubmit = async (e) => {
  e.preventDefault(); $("#formMsg").textContent = "";
  const body = Object.fromEntries(["title", "description", "category", "priority", "status", "deadline"].map((k) => [k, $("#" + k).value]));
  try {
    await (editingId ? api("/tasks/" + editingId, "PUT", body) : api("/tasks", "POST", body));
    resetForm(); refresh();
  } catch (err) { $("#formMsg").textContent = err.message; }
};

["#search", "#fStatus", "#fPriority", "#fCategory"].forEach((id) =>
  $(id).addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 250); }));

api("/auth/me").then((d) => showApp(d.name)).catch(showAuth);
