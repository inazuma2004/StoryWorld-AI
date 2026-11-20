const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

// -- Session : jeton de connexion, gardé dans le navigateur ------------------
const TOKEN_KEY = "storyworld.token";
let token = (() => {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
})();
let onAuthLost = () => {};

function setToken(value) {
  token = value;
  try {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Stockage indisponible (navigation privée) : la session dure le temps de l'onglet.
  }
}

export const hasToken = () => Boolean(token);
/** Appelé quand l'API refuse le jeton (expiré ou déconnecté ailleurs). */
export const setAuthLostHandler = (handler) => {
  onAuthLost = handler;
};

/** Les liens ouverts par le navigateur (PDF, ZIP, trame) portent le jeton en paramètre. */
const withToken = (url) =>
  token ? `${url}${url.includes("?") ? "&" : "?"}access_token=${encodeURIComponent(token)}` : url;

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      "Impossible de contacter le serveur. Vérifiez que l'API est démarrée.",
    );
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    if (response.status === 401 && !path.startsWith("/api/v1/auth/")) {
      setToken(null);
      onAuthLost();
    }
    throw new Error(formatError(body.detail, response.status));
  }
  return response.status === 204 ? null : response.json();
}

async function authenticate(kind, email, password) {
  const result = await request(`/api/v1/auth/${kind}`, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setToken(result.token);
  return result;
}

export const login = (email, password) => authenticate("login", email, password);
export const register = (email, password) => authenticate("register", email, password);
export const currentUser = () => request("/api/v1/auth/me");
export async function logout() {
  try {
    await request("/api/v1/auth/logout", { method: "POST" });
  } finally {
    setToken(null);
  }
}

function formatError(detail, status) {
  if (!detail) return `Erreur HTTP ${status}`;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || JSON.stringify(item)).join(" ; ");
  }
  if (Array.isArray(detail.issues)) {
    return `${detail.message || "Scénario invalide"} : ${detail.issues
      .map((issue) => issue.message)
      .join(" ; ")}`;
  }
  return detail.message || JSON.stringify(detail);
}

/** Construit l'URL absolue d'un média servi par l'API. */
export function mediaUrl(path) {
  if (!path) return null;
  if (/^https?:\/\//.test(path)) return path;
  return `${API_BASE}${path}`;
}

export function exportPdfUrl(projectId) {
  return withToken(`${API_BASE}/api/v1/projects/${projectId}/export/pdf`);
}

export function exportImagesUrl(projectId) {
  return withToken(`${API_BASE}/api/v1/projects/${projectId}/export/images`);
}

export async function getLabStatus() {
  return request("/api/v1/lab/status");
}

export async function trainLabModel(model, options = {}) {
  return request(`/api/v1/lab/train/${model}`, {
    method: "POST",
    body: JSON.stringify(options),
  });
}

export async function generateStory(input) {
  return request("/api/v1/generate", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function createProject(payload) {
  return request("/api/v1/projects", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listProjects() {
  return request("/api/v1/projects");
}

export async function health() {
  return request("/health");
}

const json = (method, body) => ({ method, body: body && JSON.stringify(body) });

export const getProject = (id) => request(`/api/v1/projects/${id}`);
export const updateProject = (id, story) =>
  request(`/api/v1/projects/${id}`, json("PUT", { story }));
export const duplicateProject = (id) =>
  request(`/api/v1/projects/${id}/duplicate`, json("POST"));
export const listVersions = (id) => request(`/api/v1/projects/${id}/versions`);
export const restoreVersion = (id, versionId) =>
  request(`/api/v1/projects/${id}/versions/${versionId}/restore`, json("POST"));
export const generatePortraits = (id) =>
  request(`/api/v1/projects/${id}/portraits`, json("POST"));
export const generatePanel = (id, numero, newVersion = true) =>
  request(
    `/api/v1/projects/${id}/panels/${numero}/generate?new_version=${newVersion}`,
    json("POST"),
  );
/** Impression sur le serveur : elle continue même si l'onglet est fermé. */
export const startPrint = (id, newVersion = false, onlyPending = false) =>
  request(
    `/api/v1/projects/${id}/print`,
    json("POST", { new_version: newVersion, only_pending: onlyPending }),
  );
export const printStatus = (id) => request(`/api/v1/projects/${id}/print`);
export const resumeEngines = () => request("/api/v1/engines/resume", json("POST"));
export const reviewProject = (id) => request(`/api/v1/projects/${id}/review`, json("POST"));
export const loadDemo = () => request("/api/v1/demo", json("POST"));

export const deleteProject = (id) => request(`/api/v1/projects/${id}`, { method: "DELETE" });

// -- Modèles génératifs maison : VAE de palettes, DCGAN de trames -------------
export const getEngines = () => request("/api/v1/engines");
export const getPaletteMap = () => request("/api/v1/generative/palette-map");
export const setPalette = (id, z) =>
  request(`/api/v1/projects/${id}/palette`, json("POST", { z }));
export const rerollTrame = (id) => request(`/api/v1/projects/${id}/trame`, json("POST"));
/** Texture DCGAN du projet ; la graine dans l'URL invalide le cache du navigateur. */
export const trameUrl = (story, w = 512, h = 512) =>
  story?.project_id && story.trame_seed != null
    ? withToken(
        `${API_BASE}/api/v1/projects/${story.project_id}/trame.png?w=${w}&h=${h}&s=${story.trame_seed}&p=${encodeURIComponent((story.palette || []).join(""))}`,
      )
    : null;
