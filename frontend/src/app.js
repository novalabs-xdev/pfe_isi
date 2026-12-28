const state = {
  accessToken: localStorage.getItem("suppfe_access") || "",
  refreshToken: localStorage.getItem("suppfe_refresh") || "",
  user: null,
  selectedProjectId: null,
  dashboard: null,
  pageSize: 10,
  pages: {
    projects: 1,
    topics: 1,
    staff: 1,
    students: 1,
    supervision: 1,
    defenses: 1,
  },
};

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showAlert(message, type = "ok") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  const icon = document.createElement("i");
  icon.setAttribute("data-lucide", type === "err" ? "alert-circle" : "check-circle-2");
  const span = document.createElement("span");
  span.textContent = String(message || "");
  toast.appendChild(icon);
  toast.appendChild(span);
  container.appendChild(toast);
  if (window.lucide) window.lucide.createIcons();
  setTimeout(() => toast.remove(), 4500);
}

let refreshPromise = null;

async function refreshAccessToken() {
  if (!state.refreshToken) return false;
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const resp = await fetch("/api/v1/auth/refresh/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: state.refreshToken }),
      });
      if (!resp.ok) return false;
      const data = await resp.json();
      if (!data.access) return false;
      state.accessToken = data.access;
      localStorage.setItem("suppfe_access", data.access);
      if (data.refresh) {
        state.refreshToken = data.refresh;
        localStorage.setItem("suppfe_refresh", data.refresh);
      }
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

async function apiFetch(path, options = {}, _retried = false) {
  const headers = { ...(options.headers || {}) };
  if (state.accessToken && options.skipAuth !== true) {
    headers["Authorization"] = `Bearer ${state.accessToken}`;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const resp = await fetch(`/api/v1${path}`, { ...options, headers });

  if (resp.status === 401 && !_retried && options.skipAuth !== true && state.refreshToken) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiFetch(path, options, true);
    }
    logout();
    throw new Error("Session expirée. Veuillez vous reconnecter.");
  }

  const text = await resp.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: `Erreur serveur (${resp.status})` };
    }
  }
  if (!resp.ok) {
    const detail = data?.detail || JSON.stringify(data) || `Erreur HTTP ${resp.status}`;
    const err = new Error(detail);
    err.status = resp.status;
    throw err;
  }
  return data;
}

function paginateItems(key, items) {
  const totalPages = Math.max(1, Math.ceil(items.length / state.pageSize));
  const current = Math.min(Math.max(1, state.pages[key] || 1), totalPages);
  state.pages[key] = current;
  const start = (current - 1) * state.pageSize;
  return {
    slice: items.slice(start, start + state.pageSize),
    current,
    totalPages,
    total: items.length,
  };
}

function buildPaginationHtml(key, current, totalPages, total) {
  return `
    <div class="pagination-bar">
      <span>${total} élément${total > 1 ? "s" : ""} · Page ${current} / ${totalPages}</span>
      <div class="pagination-controls">
        <button class="btn btn-secondary btn-sm" type="button" data-page-key="${escapeHtml(key)}" data-page-dir="-1" ${current <= 1 ? "disabled" : ""}>Précédent</button>
        <button class="btn btn-secondary btn-sm" type="button" data-page-key="${escapeHtml(key)}" data-page-dir="1" ${current >= totalPages ? "disabled" : ""}>Suivant</button>
      </div>
    </div>
  `;
}

function bindPagination(container, rerenderFn) {
  container.querySelectorAll("[data-page-key]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.pageKey;
      const dir = Number(btn.dataset.pageDir);
      state.pages[key] = (state.pages[key] || 1) + dir;
      rerenderFn();
    });
  });
}

function showImagePreview(imgId, emptyId, src) {
  const img = document.getElementById(imgId);
  const empty = document.getElementById(emptyId);
  if (!img || !empty) return;
  img.src = src;
  img.classList.remove("hidden");
  empty.classList.add("hidden");
}

const SAFE_CSS_COLOR_RE =
  /^(#[0-9a-fA-F]{3,8}|rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}(\s*,\s*(0|1|0?\.\d+))?\s*\)|hsla?\(\s*\d{1,3}\s*,\s*\d{1,3}%\s*,\s*\d{1,3}%(\s*,\s*(0|1|0?\.\d+))?\s*\))$/;

function isValidCssColor(value) {
  return typeof value === "string" && SAFE_CSS_COLOR_RE.test(value.trim());
}

async function apiFetchBlob(url, _retried = false) {
  const resp = await fetch(url, {
    headers: { Authorization: `Bearer ${state.accessToken}` },
  });
  if (resp.status === 401 && !_retried && state.refreshToken) {
    const refreshed = await refreshAccessToken();
    if (refreshed) return apiFetchBlob(url, true);
    logout();
    throw new Error("Session expirée. Veuillez vous reconnecter.");
  }
  if (!resp.ok) throw new Error(`Téléchargement refusé (HTTP ${resp.status})`);
  return resp.blob();
}

function applyPlatformSettings(s) {
  if (isValidCssColor(s.primary_color)) {
    document.documentElement.style.setProperty("--primary", s.primary_color.trim());
    document.documentElement.style.setProperty("--primary-hover", s.primary_color.trim());
  }
  if (isValidCssColor(s.secondary_color)) {
    document.documentElement.style.setProperty("--secondary", s.secondary_color.trim());
  }
  if (s.platform_name) {
    const brandName = document.getElementById("brand-name");
    if (brandName) brandName.textContent = s.platform_name;
    document.title = s.platform_name;
  }
  const logoEl = document.getElementById("brand-logo");
  if (logoEl && s.logo_url) {
    logoEl.src = `${s.logo_url}?t=${Date.now()}`;
    logoEl.classList.remove("hidden");
  }
  const favEl = document.getElementById("dynamic-favicon");
  if (favEl && s.favicon_url) {
    favEl.href = `${s.favicon_url}?t=${Date.now()}`;
  }
}

async function loadPlatformSettings() {
  try {
    const s = await apiFetch("/settings/", { skipAuth: true });
    applyPlatformSettings(s);
    const nameInput = document.getElementById("set-name");
    if (nameInput) {
      nameInput.value = s.platform_name || "SupPFE · ISI-Suptech";
      const prim = s.primary_color || "#1e40af";
      const sec = s.secondary_color || "#3b82f6";
      document.getElementById("set-primary").value = prim;
      document.getElementById("set-secondary").value = sec;
      if (/^#[0-9a-fA-F]{6}$/.test(prim)) document.getElementById("set-primary-picker").value = prim;
      if (/^#[0-9a-fA-F]{6}$/.test(sec)) document.getElementById("set-secondary-picker").value = sec;

      if (s.logo_url) showImagePreview("preview-logo", "preview-logo-empty", `${s.logo_url}?t=${Date.now()}`);
      if (s.favicon_url) showImagePreview("preview-favicon", "preview-favicon-empty", `${s.favicon_url}?t=${Date.now()}`);
    }
  } catch {
    // Fallback silencieux sur les couleurs CSS par défaut
  }
}

function renderStaff(items) {
  const container = document.getElementById("staff-list");
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucun enseignant enregistré.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("staff", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Enseignant</th>
          <th>Email</th>
          <th>Spécialité</th>
          <th>Grade</th>
          <th>Profils</th>
          <th>Encadrements</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map((u) => {
            const sp = u.staff_profile || {};
            const roles = [];
            if (sp.can_supervise) roles.push('<span class="badge ok">Encadreur</span>');
            if (sp.can_be_juror) roles.push('<span class="badge">Jury</span>');
            return `
            <tr>
              <td data-label="Enseignant"><strong>${escapeHtml(u.full_name)}</strong></td>
              <td data-label="Email" class="muted">${escapeHtml(u.email)}</td>
              <td data-label="Spécialité">${escapeHtml(sp.specialty || "—")}</td>
              <td data-label="Grade">${escapeHtml(sp.grade || "—")}</td>
              <td data-label="Profils">${roles.join(" ") || "<span class='muted'>Enseignant</span>"}</td>
              <td data-label="Encadrements">${Number(u.supervised_count || 0)} / ${Number(sp.max_supervisions ?? 0)}</td>
            </tr>`;
          })
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("staff", current, totalPages, total)}
  `;
  bindPagination(container, () => renderStaff(items));
}

function renderStudents(items) {
  const container = document.getElementById("students-list");
  if (!container) return;
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucun étudiant enregistré.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("students", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Étudiant</th>
          <th>Email</th>
          <th>Matricule</th>
          <th>Niveau</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map(
            (s) => `
          <tr>
            <td data-label="Étudiant"><strong>${escapeHtml(s.full_name)}</strong></td>
            <td data-label="Email" class="muted">${escapeHtml(s.email)}</td>
            <td data-label="Matricule"><span class="badge">${escapeHtml(s.matricule || "—")}</span></td>
            <td data-label="Niveau">${escapeHtml(s.level || "—")}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("students", current, totalPages, total)}
  `;
  bindPagination(container, () => renderStudents(items));
}

async function loadSession() {
  if (!state.accessToken) {
    document.getElementById("mobile-bar").classList.add("hidden");
    document.getElementById("login-view").classList.remove("hidden");
    document.getElementById("app-view").classList.add("hidden");
    return;
  }
  try {
    const dashboard = await apiFetch("/dashboard/");
    state.dashboard = dashboard;
    state.user = dashboard.user;

    document.getElementById("mobile-bar").classList.remove("hidden");
    document.getElementById("login-view").classList.add("hidden");
    document.getElementById("app-view").classList.remove("hidden");
    document.getElementById("user-name").textContent = state.user.full_name;
    document.getElementById("user-role").textContent = state.user.role;

    const isAdmin = state.user.role === "ADMIN";
    const isStaff = state.user.role === "STAFF";
    const isStaffOrAdmin = isAdmin || isStaff;
    const isStudent = state.user.role === "STUDENT";
    const canSupervise = Boolean(state.user.staff_profile?.can_supervise);
    const canBeJuror = Boolean(state.user.staff_profile?.can_be_juror);

    document.getElementById("open-project-modal").classList.toggle("hidden", !(isAdmin || isStudent));
    document.getElementById("open-supervision-modal").classList.toggle("hidden", !(isAdmin || isStudent));
    document.getElementById("open-topic-modal").classList.toggle("hidden", !isStaffOrAdmin);
    document.getElementById("nav-staff").classList.toggle("hidden", !isStaffOrAdmin);
    document.getElementById("nav-students").classList.toggle("hidden", !isStaffOrAdmin);
    document.getElementById("nav-supervision").classList.toggle("hidden", isStaff && !canSupervise);
    document.getElementById("nav-defenses").classList.toggle("hidden", isStaff && !canSupervise && !canBeJuror);
    document.getElementById("open-staff-modal").classList.toggle("hidden", !isAdmin);
    document.getElementById("open-student-modal").classList.toggle("hidden", !isAdmin);
    document.getElementById("open-defense-modal").classList.toggle("hidden", !(isAdmin || canSupervise));
    document.getElementById("nav-settings").classList.toggle("hidden", !isAdmin);

    document.getElementById("kpi-projects").textContent = String(dashboard.kpis.projects);
    document.getElementById("kpi-topics").textContent = String(dashboard.kpis.topics);
    document.getElementById("kpi-pending").textContent = String(dashboard.kpis.pending_requests);
    document.getElementById("kpi-defenses").textContent = String(dashboard.kpis.defenses);

    renderProjects(dashboard.projects);
    renderTopics(dashboard.topics);
    renderSupervision(dashboard.supervision_requests);
    renderDefenses(dashboard.defenses);
    if (isStaffOrAdmin) {
      renderStaff(dashboard.staff);
      renderStudents(dashboard.students || []);
    }

    if (window.lucide) window.lucide.createIcons();
  } catch (err) {
    if (err.status === 401) {
      logout();
    } else {
      showAlert(`Impossible de charger le tableau de bord : ${err.message}`, "err");
    }
  }
}

function logout() {
  state.accessToken = "";
  state.refreshToken = "";
  state.user = null;
  state.dashboard = null;
  localStorage.removeItem("suppfe_access");
  localStorage.removeItem("suppfe_refresh");
  loadSession();
}

function renderProjects(items) {
  document.getElementById("kpi-projects").textContent = String(items.length);
  const container = document.getElementById("projects-list");
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucun projet accessible pour ce compte.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("projects", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Projet</th>
          <th>Encadreur</th>
          <th>Statut</th>
          <th>Verrouillage</th>
          <th>Action</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map(
            (p) => `
          <tr>
            <td data-label="Projet"><strong>${escapeHtml(p.title)}</strong></td>
            <td data-label="Encadreur">${p.advisor_name ? escapeHtml(p.advisor_name) : "<span class='muted'>Non affecté</span>"}</td>
            <td data-label="Statut"><span class="badge">${escapeHtml(p.status)}</span></td>
            <td data-label="Verrouillage">${p.is_locked ? "Verrouillé" : "Ouvert"}</td>
            <td data-label="Action">
              <div class="row-actions" style="margin-top:0;">
                <button class="icon-btn" data-action="view-project" data-id="${Number(p.id)}" type="button" title="Voir les détails" aria-label="Voir les détails"><i data-lucide="eye"></i></button>
                ${
                  state.user.role === "ADMIN" || p.advisor === state.user.id
                    ? `<button class="icon-btn" data-action="edit-project" data-id="${Number(p.id)}" type="button" title="Modifier" aria-label="Modifier"><i data-lucide="pencil"></i></button>
                       <button class="icon-btn" data-action="delete-project" data-id="${Number(p.id)}" type="button" title="Supprimer" aria-label="Supprimer"><i data-lucide="trash-2"></i></button>`
                    : ""
                }
              </div>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("projects", current, totalPages, total)}
  `;

  bindPagination(container, () => loadPage("projects"));
  if (window.lucide) window.lucide.createIcons();
}

async function downloadDeliverable(deliverableId, fallbackName) {
  try {
    const blob = await apiFetchBlob(`/api/v1/deliverables/${deliverableId}/download/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fallbackName || `livrable_${deliverableId}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (err) {
    showAlert(err.message, "err");
  }
}

async function loadProjectDetail(projectId) {
  state.selectedProjectId = projectId;
  try {
    const [project, deliverables] = await Promise.all([
      apiFetch(`/projects/${projectId}/`),
      apiFetch(`/projects/${projectId}/deliverables/`),
    ]);

    let messages = null;
    try {
      messages = await apiFetch(`/projects/${projectId}/messages/`);
    } catch (err) {
      if (err.status !== 403) throw err;
    }

    const isAdvisorOrAdmin = state.user.role === "ADMIN" || project.advisor === state.user.id;
    const isParticipant = messages !== null;
    let students = [];
    if (isAdvisorOrAdmin && !project.is_locked) {
      try {
        students = await apiFetch("/students/");
      } catch {
        students = [];
      }
    }

    document.getElementById("proj-detail-title").textContent = project.title;
    openModalElement(document.getElementById("project-detail-modal"));
    const detail = document.getElementById("project-detail");

    const transitionsHtml =
      isAdvisorOrAdmin && project.allowed_transitions && project.allowed_transitions.length
        ? `<div class="row-actions" style="margin-bottom: 12px;">
            ${project.allowed_transitions
              .map(
                (st) =>
                  `<button class="btn btn-sm" type="button" data-action="transition-project" data-id="${Number(project.id)}" data-status="${escapeHtml(st)}">Passer à ${escapeHtml(st)}</button>`
              )
              .join("")}
          </div>`
        : "";

    const membersHtml = `
      <h3>Membres du projet (${(project.members || []).length})</h3>
      <div class="list">
        ${
          (project.members || []).length
            ? project.members
                .map(
                  (m) =>
                    `<div class="item"><strong>${escapeHtml(m.student_name)}</strong> <span class="muted">(${escapeHtml(m.student_email)}) · ${escapeHtml(m.role_in_group)}</span></div>`
                )
                .join("")
            : `<p class="muted">Aucun étudiant affecté.</p>`
        }
      </div>
      ${
        isAdvisorOrAdmin && !project.is_locked && students.length
          ? `<form id="add-member-form" class="row-actions" style="margin-top: 10px;">
              <select id="member-student-id" required>
                ${students.map((s) => `<option value="${Number(s.id)}">${escapeHtml(s.full_name)} (${escapeHtml(s.matricule || s.email)})</option>`).join("")}
              </select>
              <input id="member-role" type="text" value="Membre" placeholder="Rôle dans le groupe" />
              <button class="btn btn-sm" type="submit">Ajouter membre</button>
            </form>`
          : ""
      }
    `;

    const deliverablesHtml = `
      <h3>Livrables versionnés (${deliverables.length})</h3>
      <div class="list">
        ${
          deliverables.length
            ? deliverables
                .map(
                  (d) => `
              <div class="item">
                <div class="item-head">
                  <strong>v${Number(d.version)} — ${escapeHtml(d.title)}</strong>
                  <span class="badge">${escapeHtml(d.status)}</span>
                </div>
                <div class="mono">SHA-256: ${escapeHtml(d.sha256)}</div>
                <div class="muted">${escapeHtml(d.mime_type)} · ${Number(d.file_size)} octets · Par ${escapeHtml(d.uploaded_by_name)}</div>
                ${d.feedback ? `<div class="muted">Retour : ${escapeHtml(d.feedback)}</div>` : ""}
                <div class="row-actions">
                  <button class="btn btn-secondary btn-sm" type="button" data-action="download-deliverable" data-id="${Number(d.id)}" data-name="livrable_v${Number(d.version)}">Télécharger</button>
                  ${
                    isAdvisorOrAdmin && d.status === "SUBMITTED"
                      ? `<button class="btn btn-sm" type="button" data-action="review-deliverable" data-id="${Number(d.id)}" data-status="APPROVED">Approuver</button>
                         <button class="btn btn-secondary btn-sm" type="button" data-action="review-deliverable" data-id="${Number(d.id)}" data-status="CHANGES_REQUESTED">Demander corrections</button>`
                      : ""
                  }
                </div>
              </div>`
                )
                .join("")
            : `<p class="muted">Aucun livrable déposé.</p>`
        }
      </div>
      ${
        isParticipant
          ? `<form id="deliverable-form" class="form-stack" style="margin-top: 12px;">
              <input id="deliv-title" type="text" placeholder="Titre du livrable (PDF ou ZIP)" required />
              <input id="deliv-file" type="file" accept=".pdf,.zip" required />
              <button class="btn btn-sm" type="submit">Déposer une nouvelle version</button>
            </form>`
          : ""
      }
    `;

    const memberNames = (project.members || []).map((m) => m.student_name);
    const chatScope = project.advisor_name
      ? `Participants : ${memberNames.join(", ")}${memberNames.length ? " · " : ""}Encadreur : ${project.advisor_name}`
      : `Participants : ${memberNames.join(", ") || "Membres du groupe"} · Encadreur en attente de validation`;

    const messagesHtml = isParticipant
      ? `
        <h3>Messagerie du projet (${messages.length})</h3>
        <p class="muted" style="margin-bottom: 10px;">${escapeHtml(chatScope)}</p>
        <div class="list">
          ${
            messages.length
              ? messages
                  .map((m) => {
                    const dt = m.created_at ? new Date(m.created_at).toLocaleString("fr-FR") : "";
                    return `
                <div class="item">
                  <div class="item-head">
                    <strong>${escapeHtml(m.sender_name)}</strong>
                    <span class="badge">${escapeHtml(m.sender_role)}${dt ? ` · ${escapeHtml(dt)}` : ""}</span>
                  </div>
                  <div>${escapeHtml(m.body)}</div>
                </div>`;
                  })
                  .join("")
              : `<p class="muted">Aucun message dans ce projet.</p>`
          }
        </div>
        <form id="message-form" class="form-stack" style="margin-top: 12px;">
          <textarea id="msg-body" rows="2" placeholder="Écrire aux membres du projet${project.advisor_name ? " et à l'encadreur" : ""}..." required></textarea>
          <button class="btn btn-sm" type="submit">Envoyer</button>
        </form>
      `
      : "";

    detail.innerHTML = `
      <div class="item-head">
        <span class="muted">Encadreur : <strong>${escapeHtml(project.advisor_name || "Non affecté")}</strong> · Verrouillage : ${project.is_locked ? "Oui" : "Non"}</span>
        <span class="badge">${escapeHtml(project.status)}</span>
      </div>
      <p class="muted">${escapeHtml(project.description || "Aucune description.")}</p>
      ${transitionsHtml}
      ${membersHtml}
      ${deliverablesHtml}
      ${messagesHtml}
    `;

    document.getElementById("add-member-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch(`/projects/${projectId}/members/`, {
          method: "POST",
          body: JSON.stringify({
            student: Number(document.getElementById("member-student-id").value),
            role_in_group: document.getElementById("member-role").value || "Membre",
          }),
        });
        showAlert("Membre ajouté au projet.");
        await loadSession();
        await loadProjectDetail(projectId);
      } catch (err) {
        showAlert(err.message, "err");
      }
    });

    document.getElementById("deliverable-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const formData = new FormData();
      formData.append("title", document.getElementById("deliv-title").value);
      formData.append("file", document.getElementById("deliv-file").files[0]);
      try {
        await apiFetch(`/projects/${projectId}/deliverables/`, { method: "POST", body: formData });
        showAlert("Livrable déposé avec calcul SHA-256.");
        await loadProjectDetail(projectId);
      } catch (err) {
        showAlert(err.message, "err");
      }
    });

    document.getElementById("message-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch(`/projects/${projectId}/messages/`, {
          method: "POST",
          body: JSON.stringify({ body: document.getElementById("msg-body").value }),
        });
        await loadProjectDetail(projectId);
      } catch (err) {
        showAlert(err.message, "err");
      }
    });
  } catch (err) {
    showAlert(`Impossible d'ouvrir le projet : ${err.message}`, "err");
  }
}

window.transitionProject = async function (projectId, targetStatus) {
  try {
    await apiFetch(`/projects/${projectId}/transition/`, {
      method: "POST",
      body: JSON.stringify({ status: targetStatus }),
    });
    showAlert(`Statut du projet mis à jour : ${targetStatus}`);
    await loadSession();
    await loadProjectDetail(projectId);
  } catch (err) {
    showAlert(err.message, "err");
  }
};

window.reviewDeliverable = async function (deliverableId, newStatus) {
  const feedback = prompt("Commentaire de revue (optionnel) :") || "";
  try {
    await apiFetch(`/deliverables/${deliverableId}/review/`, {
      method: "POST",
      body: JSON.stringify({ status: newStatus, feedback }),
    });
    showAlert("Revue enregistrée.");
    if (state.selectedProjectId) await loadProjectDetail(state.selectedProjectId);
  } catch (err) {
    showAlert(err.message, "err");
  }
};

function renderTopics(items) {
  document.getElementById("kpi-topics").textContent = String(items.length);
  const container = document.getElementById("topics-list");
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucun sujet publié.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("topics", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Sujet</th>
          <th>Auteur</th>
          <th>Max étudiants</th>
          <th>Statut</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map(
            (t) => `
          <tr>
            <td data-label="Sujet">
              <div>
                <strong>${escapeHtml(t.title)}</strong>
                <div class="muted" style="margin:2px 0 0;">${escapeHtml(t.description)}</div>
              </div>
            </td>
            <td data-label="Auteur">${escapeHtml(t.author_name)}</td>
            <td data-label="Max étudiants">${Number(t.max_students)}</td>
            <td data-label="Statut"><span class="badge">${escapeHtml(t.status)}</span></td>
            <td data-label="Actions">
              ${
                state.user.role === "ADMIN" || t.author === state.user.id
                  ? `<div class="row-actions" style="margin-top:0;">
                      <button class="icon-btn" type="button" title="Modifier" aria-label="Modifier" data-action="edit-topic" data-id="${Number(t.id)}"><i data-lucide="pencil"></i></button>
                      <button class="icon-btn" type="button" title="Supprimer" aria-label="Supprimer" data-action="delete-topic" data-id="${Number(t.id)}"><i data-lucide="trash-2"></i></button>
                    </div>`
                  : "<span class='muted'>—</span>"
              }
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("topics", current, totalPages, total)}
  `;
  bindPagination(container, () => renderTopics(items));
  if (window.lucide) window.lucide.createIcons();
}

function renderSupervision(items) {
  const pendingCount = items.filter((r) => r.status === "PENDING").length;
  document.getElementById("kpi-pending").textContent = String(pendingCount);
  const container = document.getElementById("supervision-list");
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucune demande d'encadrement.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("supervision", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Projet</th>
          <th>Encadreur ciblé</th>
          <th>Statut</th>
          <th>Note</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map(
            (r) => `
          <tr>
            <td data-label="Projet"><strong>${escapeHtml(r.project_title)}</strong></td>
            <td data-label="Encadreur">${escapeHtml(r.advisor_name)}</td>
            <td data-label="Statut"><span class="badge ${r.status === "REJECTED" ? "err" : r.status === "LOCKED" ? "ok" : ""}">${escapeHtml(r.status)}</span></td>
            <td data-label="Note" class="muted">${escapeHtml(r.decision_note || (r.status === "REJECTED" ? "Demande refusée — votre dossier est conservé, vous pouvez choisir un autre encadreur." : "—"))}</td>
            <td data-label="Actions">
              ${
                r.status === "PENDING" && (state.user.role === "ADMIN" || r.advisor === state.user.id)
                  ? `<div class="row-actions" style="margin-top:0;">
                      <button class="btn btn-sm" type="button" data-action="decide-supervision" data-id="${Number(r.id)}" data-decision="accept">Accepter</button>
                      <button class="btn btn-secondary btn-sm" type="button" data-action="decide-supervision" data-id="${Number(r.id)}" data-decision="reject">Refuser</button>
                    </div>`
                  : "<span class='muted'>—</span>"
              }
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("supervision", current, totalPages, total)}
  `;
  bindPagination(container, () => renderSupervision(items));
}

window.decideSupervision = async function (reqId, action) {
  const note = prompt("Note de décision (optionnelle) :") || "";
  try {
    await apiFetch(`/supervision-requests/${reqId}/${action}/`, {
      method: "POST",
      body: JSON.stringify({ decision_note: note }),
    });
    showAlert(`Demande ${action === "accept" ? "acceptée et projet verrouillé" : "refusée"}.`);
    await loadSession();
  } catch (err) {
    showAlert(err.message, "err");
  }
};

function renderDefenses(items) {
  document.getElementById("kpi-defenses").textContent = String(items.length);
  const container = document.getElementById("defenses-list");
  if (!items.length) {
    container.innerHTML = `<p class="muted">Aucune soutenance planifiée.</p>`;
    return;
  }
  const { slice, current, totalPages, total } = paginateItems("defenses", items);
  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Projet</th>
          <th>Salle / Lien</th>
          <th>Jury</th>
          <th>Moyenne</th>
          <th>Statut</th>
          <th>Action</th>
        </tr>
      </thead>
      <tbody>
        ${slice
          .map(
            (d) => `
          <tr>
            <td data-label="Projet">
              <div>
                <strong>${escapeHtml(d.project_title)}</strong>
                <div class="muted" style="margin:2px 0 0;">
                  ${d.evaluations.map((ev) => `${escapeHtml(ev.juror_name)}: ${escapeHtml(ev.score)}/20`).join(" · ") || "Aucune note"}
                </div>
              </div>
            </td>
            <td data-label="Salle / Lien">${escapeHtml(d.room_or_link)} (${Number(d.duration_min)} min)</td>
            <td data-label="Jury">${d.jury_members.map((j) => escapeHtml(j.juror_name)).join(", ") || "—"}</td>
            <td data-label="Moyenne"><strong>${escapeHtml(d.average_score ?? "N/A")}/20</strong></td>
            <td data-label="Statut"><span class="badge">${escapeHtml(d.status)}</span></td>
            <td data-label="Action">
              <div class="row-actions" style="margin-top:0;">
                <button class="icon-btn" type="button" title="Exporter PV" aria-label="Exporter PV" data-action="download-pv" data-id="${Number(d.id)}"><i data-lucide="file-text"></i></button>
                ${
                  d.jury_members.some((j) => j.juror === state.user.id)
                    ? `<button class="btn btn-sm" type="button" data-action="evaluate-defense" data-id="${Number(d.id)}">Noter</button>`
                    : ""
                }
                ${
                  state.user.role === "ADMIN"
                    ? `<button class="icon-btn" type="button" title="Supprimer" aria-label="Supprimer" data-action="delete-defense" data-id="${Number(d.id)}"><i data-lucide="trash-2"></i></button>`
                    : ""
                }
              </div>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
    ${buildPaginationHtml("defenses", current, totalPages, total)}
  `;
  bindPagination(container, () => loadPage("defenses"));
  if (window.lucide) window.lucide.createIcons();
}

async function loadPage(resourceKey) {
  const endpoints = {
    projects: ["/projects/", renderProjects],
    topics: ["/topics/", renderTopics],
    staff: ["/staff/", renderStaff],
    students: ["/students/", renderStudents],
    supervision: ["/supervision-requests/", renderSupervision],
    defenses: ["/defenses/", renderDefenses],
  };
  const entry = endpoints[resourceKey];
  if (!entry) return;
  const [url, renderer] = entry;
  const page = state.pages[resourceKey] || 1;
  try {
    const data = await apiFetch(`${url}?page=${page}`);
    renderer(data.results || data);
  } catch (err) {
    showAlert(err.message, "err");
  }
}

async function downloadDefensePV(defenseId) {
  try {
    const blob = await apiFetchBlob(`/api/v1/defenses/${defenseId}/pv/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `pv_soutenance_${defenseId}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showAlert("Procès-verbal exporté.");
  } catch (err) {
    showAlert(err.message, "err");
  }
}

window.editProject = function (projectId) {
  const p = (state.dashboard?.projects || []).find((x) => x.id === projectId);
  if (!p) return;
  const topics = (state.dashboard?.topics || []).filter((t) => t.status === "PUBLISHED" || t.id === p.topic);
  document.getElementById("proj-topic").innerHTML =
    `<option value="">— Aucun sujet lié —</option>` +
    topics.map((t) => `<option value="${Number(t.id)}">${escapeHtml(t.title)}</option>`).join("");
  document.getElementById("proj-id").value = String(p.id);
  document.getElementById("proj-title").value = p.title;
  document.getElementById("proj-desc").value = p.description || "";
  document.getElementById("proj-topic").value = p.topic ? String(p.topic) : "";
  document.getElementById("proj-modal-title").textContent = "Modifier le projet";
  document.getElementById("proj-submit-btn").textContent = "Enregistrer";
  openModalElement(document.getElementById("project-modal"));
};

window.deleteProject = async function (projectId) {
  if (!confirm("Supprimer définitivement ce projet et ses livrables ?")) return;
  try {
    await apiFetch(`/projects/${projectId}/`, { method: "DELETE" });
    showAlert("Projet supprimé.");
    await loadSession();
  } catch (err) {
    showAlert(err.message, "err");
  }
};

window.editTopic = function (topicId) {
  const t = (state.dashboard?.topics || []).find((x) => x.id === topicId);
  if (!t) return;
  document.getElementById("topic-id").value = String(t.id);
  document.getElementById("topic-title").value = t.title;
  document.getElementById("topic-desc").value = t.description || "";
  document.getElementById("topic-max").value = String(t.max_students);
  document.getElementById("topic-modal-title").textContent = "Modifier le sujet";
  document.getElementById("topic-submit-btn").textContent = "Enregistrer";
  openModalElement(document.getElementById("topic-modal"));
};

window.deleteTopic = async function (topicId) {
  if (!confirm("Supprimer ce sujet ?")) return;
  try {
    await apiFetch(`/topics/${topicId}/`, { method: "DELETE" });
    showAlert("Sujet supprimé.");
    await loadSession();
  } catch (err) {
    showAlert(err.message, "err");
  }
};

window.deleteDefense = async function (defenseId) {
  if (!confirm("Supprimer cette soutenance ?")) return;
  try {
    await apiFetch(`/defenses/${defenseId}/`, { method: "DELETE" });
    showAlert("Soutenance supprimée.");
    await loadSession();
  } catch (err) {
    showAlert(err.message, "err");
  }
};

function openModalElement(modal) {
  if (!modal) return;
  modal.classList.remove("hidden");
  document.body.style.overflow = "hidden";
  const firstInput = modal.querySelector("input:not([type='hidden']), select, textarea");
  if (firstInput) firstInput.focus();
  if (window.lucide) window.lucide.createIcons();
}

function closeModalElement(modal) {
  if (!modal) return;
  modal.classList.add("hidden");
  const anyOpen = document.querySelector(".modal-overlay:not(.hidden)");
  if (!anyOpen) document.body.style.overflow = "";
}

window.promptEvaluation = function (defenseId) {
  document.getElementById("eval-defense-id").value = String(defenseId);
  document.getElementById("eval-score").value = "";
  document.getElementById("eval-comment").value = "";
  openModalElement(document.getElementById("eval-modal"));
};

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) window.lucide.createIcons();
  loadPlatformSettings();
  loadSession();

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-overlay:not(.hidden)").forEach(closeModalElement);
    }
  });

  const bindModal = (modalId, openId, closeId, cancelId, onOpen) => {
    const modal = document.getElementById(modalId);
    if (!modal) return { open: () => {}, close: () => {} };
    const close = () => closeModalElement(modal);
    const open = async () => {
      if (onOpen) await onOpen();
      openModalElement(modal);
    };
    document.getElementById(openId)?.addEventListener("click", open);
    document.getElementById(closeId)?.addEventListener("click", close);
    document.getElementById(cancelId)?.addEventListener("click", close);
    modal.addEventListener("click", (e) => {
      if (e.target === modal) close();
    });
    return { open, close };
  };

  const projectModalCtrl = bindModal(
    "project-modal",
    "open-project-modal",
    "close-project-modal",
    "cancel-project-modal",
    async () => {
      document.getElementById("proj-id").value = "";
      document.getElementById("project-form").reset();
      document.getElementById("proj-modal-title").textContent = "Nouveau dossier PFE";
      document.getElementById("proj-submit-btn").textContent = "Créer le dossier";
      const topics = (state.dashboard?.topics || []).filter((t) => t.status === "PUBLISHED");
      document.getElementById("proj-topic").innerHTML =
        `<option value="">— Choisir un sujet —</option>` +
        topics.map((t) => `<option value="${Number(t.id)}" data-title="${escapeHtml(t.title)}">${escapeHtml(t.title)}</option>`).join("");
      let supervisors = [];
      try {
        supervisors = await apiFetch("/supervisors/");
      } catch {
        supervisors = [];
      }
      document.getElementById("proj-advisor").innerHTML =
        `<option value="">— Choisir un encadreur plus tard —</option>` +
        supervisors
          .map((u) => `<option value="${Number(u.id)}">${escapeHtml(u.full_name)} (${escapeHtml(u.specialty)})</option>`)
          .join("");
    }
  );
  const topicModalCtrl = bindModal(
    "topic-modal",
    "open-topic-modal",
    "close-topic-modal",
    "cancel-topic-modal",
    () => {
      document.getElementById("topic-id").value = "";
      document.getElementById("topic-form").reset();
      document.getElementById("topic-modal-title").textContent = "Nouveau sujet de PFE";
      document.getElementById("topic-submit-btn").textContent = "Publier le sujet";
    }
  );
  const staffModalCtrl = bindModal("staff-modal", "open-staff-modal", "close-staff-modal", "cancel-staff-modal");
  const studentModalCtrl = bindModal("student-modal", "open-student-modal", "close-student-modal", "cancel-student-modal");

  const supModalCtrl = bindModal(
    "supervision-modal",
    "open-supervision-modal",
    "close-supervision-modal",
    "cancel-supervision-modal",
    async () => {
      const projects = (state.dashboard?.projects || []).filter((p) => !p.is_locked);
      let supervisors = [];
      try {
        supervisors = await apiFetch("/supervisors/");
      } catch (err) {
        showAlert(err.message, "err");
      }
      document.getElementById("sup-project").innerHTML = projects.length
        ? projects.map((p) => `<option value="${Number(p.id)}">${escapeHtml(p.title)}</option>`).join("")
        : `<option value="">Aucun projet ouvert</option>`;
      document.getElementById("sup-advisor").innerHTML = supervisors.length
        ? supervisors
            .map((u) => `<option value="${Number(u.id)}">${escapeHtml(u.full_name)} (${escapeHtml(u.specialty)})</option>`)
            .join("")
        : `<option value="">Aucun encadreur disponible</option>`;
    }
  );

  const defModalCtrl = bindModal(
    "defense-modal",
    "open-defense-modal",
    "close-defense-modal",
    "cancel-defense-modal",
    () => {
      const scheduledProjectIds = new Set((state.dashboard?.defenses || []).map((d) => d.project));
      const projects = (state.dashboard?.projects || []).filter(
        (p) => !scheduledProjectIds.has(p.id) && p.status === "VALIDABLE_SOUTENANCE"
      );
      const jurors = (state.dashboard?.staff || []).filter((u) => u.staff_profile?.can_be_juror);
      document.getElementById("def-project").innerHTML = projects.length
        ? projects.map((p) => `<option value="${Number(p.id)}">${escapeHtml(p.title)}</option>`).join("")
        : `<option value="">Aucun projet au statut VALIDABLE_SOUTENANCE</option>`;
      document.getElementById("def-jurors").innerHTML = jurors
        .map((u) => `<option value="${Number(u.id)}">${escapeHtml(u.full_name)} (${escapeHtml(u.staff_profile.grade)})</option>`)
        .join("");
    }
  );

  const evalModalCtrl = bindModal("eval-modal", null, "close-eval-modal", "cancel-eval-modal");
  const reviewModalCtrl = bindModal("review-modal", null, "close-review-modal", "cancel-review-modal");
  const decisionModalCtrl = bindModal("decision-modal", null, "close-decision-modal", "cancel-decision-modal");
  bindModal("project-detail-modal", null, "close-project-detail-modal", null);

  // Délégation d'événements globale (zéro onclick inline -> CSP script-src 'self')
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = Number(btn.dataset.id);
    if (action === "view-project") loadProjectDetail(id);
    else if (action === "edit-project") window.editProject(id);
    else if (action === "delete-project") window.deleteProject(id);
    else if (action === "transition-project") window.transitionProject(id, btn.dataset.status);
    else if (action === "download-deliverable") downloadDeliverable(id, btn.dataset.name);
    else if (action === "review-deliverable") {
      document.getElementById("review-deliverable-id").value = String(id);
      document.getElementById("review-status").value = btn.dataset.status;
      document.getElementById("review-feedback").value = "";
      openModalElement(document.getElementById("review-modal"));
    } else if (action === "edit-topic") window.editTopic(id);
    else if (action === "delete-topic") window.deleteTopic(id);
    else if (action === "decide-supervision") {
      document.getElementById("decision-req-id").value = String(id);
      document.getElementById("decision-action").value = btn.dataset.decision;
      document.getElementById("decision-note").value = "";
      openModalElement(document.getElementById("decision-modal"));
    } else if (action === "download-pv") downloadDefensePV(id);
    else if (action === "evaluate-defense") window.promptEvaluation(id);
    else if (action === "delete-defense") window.deleteDefense(id);
  });

  document.getElementById("review-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const deliverableId = Number(document.getElementById("review-deliverable-id").value);
    const newStatus = document.getElementById("review-status").value;
    const feedback = document.getElementById("review-feedback").value;
    try {
      await apiFetch(`/deliverables/${deliverableId}/review/`, {
        method: "POST",
        body: JSON.stringify({ status: newStatus, feedback }),
      });
      reviewModalCtrl.close();
      showAlert("Revue enregistrée.");
      if (state.selectedProjectId) await loadProjectDetail(state.selectedProjectId);
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("decision-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const reqId = Number(document.getElementById("decision-req-id").value);
    const decision = document.getElementById("decision-action").value;
    const note = document.getElementById("decision-note").value;
    try {
      await apiFetch(`/supervision-requests/${reqId}/${decision}/`, {
        method: "POST",
        body: JSON.stringify({ decision_note: note }),
      });
      decisionModalCtrl.close();
      showAlert(`Demande ${decision === "accept" ? "acceptée et projet verrouillé" : "refusée"}.`);
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  // Synchronisation sélecteur couleur <-> champ texte (HEX / RGBA / HSL)
  const syncColor = (pickerId, textId) => {
    const picker = document.getElementById(pickerId);
    const text = document.getElementById(textId);
    if (!picker || !text) return;
    picker.addEventListener("input", () => {
      text.value = picker.value;
    });
    text.addEventListener("input", () => {
      if (/^#[0-9a-fA-F]{6}$/.test(text.value.trim())) {
        picker.value = text.value.trim();
      }
    });
  };
  syncColor("set-primary-picker", "set-primary");
  syncColor("set-secondary-picker", "set-secondary");

  const bindPreview = (inputId, imgId, emptyId) => {
    const input = document.getElementById(inputId);
    if (!input) return;
    input.addEventListener("change", () => {
      const file = input.files?.[0];
      if (!file) return;
      showImagePreview(imgId, emptyId, URL.createObjectURL(file));
    });
  };
  bindPreview("set-logo-file", "preview-logo", "preview-logo-empty");
  bindPreview("set-favicon-file", "preview-favicon", "preview-favicon-empty");

  // Pré-remplissage automatique du titre du dossier PFE lors de la sélection d'un sujet
  document.getElementById("proj-topic")?.addEventListener("change", (e) => {
    const selected = e.target.selectedOptions?.[0];
    const topicTitle = selected?.dataset?.title;
    if (topicTitle) {
      document.getElementById("proj-title").value = topicTitle;
    }
  });

  document.getElementById("project-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const projId = document.getElementById("proj-id").value;
    const topicVal = document.getElementById("proj-topic").value;
    const advisorVal = document.getElementById("proj-advisor")?.value;
    const payload = {
      title: document.getElementById("proj-title").value,
      description: document.getElementById("proj-desc").value,
      topic: topicVal ? Number(topicVal) : null,
    };
    try {
      if (projId) {
        await apiFetch(`/projects/${projId}/`, { method: "PATCH", body: JSON.stringify(payload) });
        showAlert("Projet mis à jour.");
      } else {
        const created = await apiFetch("/projects/", { method: "POST", body: JSON.stringify(payload) });
        if (advisorVal) {
          await apiFetch("/supervision-requests/", {
            method: "POST",
            body: JSON.stringify({ project: created.id, advisor: Number(advisorVal) }),
          });
          showAlert("Projet créé et demande d'encadrement envoyée à l'encadreur.");
        } else {
          showAlert("Projet créé avec succès.");
        }
      }
      document.getElementById("project-form").reset();
      projectModalCtrl.close();
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("student-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/students/", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("stu-name").value,
          email: document.getElementById("stu-email").value,
          password: document.getElementById("stu-password").value,
          matricule: document.getElementById("stu-matricule").value,
          level: document.getElementById("stu-level").value,
        }),
      });
      document.getElementById("student-form").reset();
      studentModalCtrl.close();
      showAlert("Étudiant ajouté avec succès.");
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("supervision-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const project = Number(document.getElementById("sup-project").value);
    const advisor = Number(document.getElementById("sup-advisor").value);
    if (!project || !advisor) return showAlert("Sélectionnez un projet et un encadreur.", "err");
    try {
      await apiFetch("/supervision-requests/", {
        method: "POST",
        body: JSON.stringify({ project, advisor }),
      });
      supModalCtrl.close();
      showAlert("Demande d'encadrement créée.");
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("defense-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const project = Number(document.getElementById("def-project").value);
    const scheduled_at = new Date(document.getElementById("def-date").value).toISOString();
    const duration_min = Number(document.getElementById("def-duration").value);
    const room_or_link = document.getElementById("def-room").value;
    const juror_ids = Array.from(document.getElementById("def-jurors").selectedOptions).map((o) => Number(o.value));
    if (!project) return showAlert("Sélectionnez un projet valide.", "err");
    try {
      await apiFetch("/defenses/", {
        method: "POST",
        body: JSON.stringify({ project, scheduled_at, duration_min, room_or_link, juror_ids }),
      });
      defModalCtrl.close();
      document.getElementById("defense-form").reset();
      showAlert("Soutenance planifiée avec succès.");
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("eval-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const defenseId = Number(document.getElementById("eval-defense-id").value);
    const score = document.getElementById("eval-score").value;
    const comment = document.getElementById("eval-comment").value;
    try {
      await apiFetch(`/defenses/${defenseId}/evaluations/`, {
        method: "POST",
        body: JSON.stringify({ score, comment }),
      });
      evalModalCtrl.close();
      showAlert("Évaluation enregistrée.");
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("staff-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/staff/", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("staff-name").value,
          email: document.getElementById("staff-email").value,
          password: document.getElementById("staff-password").value,
          specialty: document.getElementById("staff-specialty").value,
          grade: document.getElementById("staff-grade").value,
          max_supervisions: Number(document.getElementById("staff-max").value),
          can_supervise: document.getElementById("staff-can-supervise").checked,
          can_be_juror: document.getElementById("staff-can-juror").checked,
        }),
      });
      document.getElementById("staff-form").reset();
      staffModalCtrl.close();
      showAlert("Enseignant ajouté avec succès.");
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.getElementById("settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData();
    formData.append("platform_name", document.getElementById("set-name").value);
    formData.append("primary_color", document.getElementById("set-primary").value);
    formData.append("secondary_color", document.getElementById("set-secondary").value);
    const logoFile = document.getElementById("set-logo-file").files[0];
    const favFile = document.getElementById("set-favicon-file").files[0];
    if (logoFile) formData.append("logo", logoFile);
    if (favFile) formData.append("favicon", favFile);

    try {
      const updated = await apiFetch("/settings/", { method: "PATCH", body: formData });
      applyPlatformSettings(updated);
      showAlert("Paramètres de la plateforme enregistrés.");
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  document.querySelectorAll(".demo-fill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("login-email").value = btn.dataset.email;
      document.getElementById("login-password").value = btn.dataset.pass;
    });
  });

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await apiFetch("/auth/login/", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          email: document.getElementById("login-email").value,
          password: document.getElementById("login-password").value,
        }),
      });
      state.accessToken = data.access;
      state.refreshToken = data.refresh || "";
      localStorage.setItem("suppfe_access", data.access);
      if (data.refresh) localStorage.setItem("suppfe_refresh", data.refresh);
      await loadSession();
    } catch (err) {
      showAlert(`Connexion échouée : ${err.message}`, "err");
    }
  });

  document.getElementById("logout-btn").addEventListener("click", logout);

  document.getElementById("topic-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const topicId = document.getElementById("topic-id").value;
    const payload = {
      title: document.getElementById("topic-title").value,
      description: document.getElementById("topic-desc").value,
      max_students: Number(document.getElementById("topic-max").value),
      status: "PUBLISHED",
    };
    try {
      if (topicId) {
        await apiFetch(`/topics/${topicId}/`, { method: "PATCH", body: JSON.stringify(payload) });
        showAlert("Sujet mis à jour.");
      } else {
        await apiFetch("/topics/", { method: "POST", body: JSON.stringify(payload) });
        showAlert("Sujet publié avec succès.");
      }
      document.getElementById("topic-form").reset();
      topicModalCtrl.close();
      await loadSession();
    } catch (err) {
      showAlert(err.message, "err");
    }
  });

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const closeDrawer = () => {
    sidebar.classList.remove("open");
    backdrop.classList.add("hidden");
  };

  document.getElementById("menu-toggle").addEventListener("click", () => {
    const opening = !sidebar.classList.contains("open");
    sidebar.classList.toggle("open", opening);
    backdrop.classList.toggle("hidden", !opening);
  });
  backdrop.addEventListener("click", closeDrawer);

  document.querySelectorAll(".nav-item").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      tab.classList.add("active");
      document.getElementById(`tab-${tab.dataset.tab}`).classList.remove("hidden");
      closeDrawer();
    });
  });
});
