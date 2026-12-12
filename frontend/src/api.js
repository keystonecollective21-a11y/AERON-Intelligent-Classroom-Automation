const BASE = import.meta.env.VITE_API_BASE || "";
const KEY = "aeron.token";

export const getToken = () => sessionStorage.getItem(KEY);
export const clearToken = () => sessionStorage.removeItem(KEY);

async function request(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(`${BASE}${path}`, { ...options, headers });
  } catch {
    const err = new Error("Can't reach the Aeron server. Check that the backend is running.");
    err.status = 0;
    throw err;
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(body.detail) ? body.detail[0]?.msg?.replace(/^Value error, /, "") : body.detail;
    const err = new Error(typeof detail === "string" ? detail : "Something went wrong.");
    err.status = res.status;
    throw err;
  }
  return body;
}

export async function login(username, password) {
  const { token } = await request("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
  sessionStorage.setItem(KEY, token);
}
export const getDevices = () => request("/api/devices");
export const getActivity = (limit = 30) => request(`/api/activity?limit=${limit}`);
export const getEnergy = (hours = 24) => request(`/api/energy?hours=${hours}`);
export const getCommand = (id) => request(`/api/commands/${id}`);
export const sendCommand = (deviceId, state) =>
  request(`/api/devices/${deviceId}/command`, { method: "POST", body: JSON.stringify({ state }) });
export const getSchedules = () => request("/api/schedules");
export const createSchedules = (payload) => request("/api/schedules", { method: "POST", body: JSON.stringify(payload) });
export const setScheduleEnabled = (id, enabled) =>
  request(`/api/schedules/${id}/enabled`, { method: "POST", body: JSON.stringify({ enabled }) });
export const deleteSchedule = (id) => request(`/api/schedules/${id}`, { method: "DELETE" });
export const getNotifications = () => request("/api/notifications?limit=30");
export const markNotificationsRead = () => request("/api/notifications/read", { method: "POST" });

export const getMe = () => request('/api/me');
export const getForecast = () => request('/api/energy/forecast');
export const getUsers = () => request('/api/users');
export const createUser = (payload) => request('/api/users', {method:'POST',body:JSON.stringify(payload)});
export async function downloadReport(kind) {
  const res = await fetch(`${BASE}/api/reports/energy.${kind}`, {headers:{Authorization:`Bearer ${getToken()}`}});
  if(!res.ok) { const b=await res.json().catch(()=>({})); throw new Error(b.detail || 'Report export failed.'); }
  const blob=await res.blob(); const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download=`aeron-energy-report.${kind}`; a.click(); URL.revokeObjectURL(url);
}
