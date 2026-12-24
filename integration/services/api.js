let csrf

export async function api(path, method = "GET", data) {
  const options = {method, credentials: "same-origin", cache: "no-store", headers: {}}
  if (method !== "GET") {
    csrf ??= (await api("/csrf")).csrf_token
    options.headers["X-CSRF-Token"] = csrf
    if (data instanceof FormData) options.body = data
    else if (data !== undefined) {
      options.headers["Content-Type"] = "application/json"
      options.body = JSON.stringify(data)
    }
  }
  const response = await fetch("/api/v1" + path, options)
  if (response.status === 204) {
    if (path === "/session" || path === "/me/password") csrf = null
    return null
  }
  const result = await response.json().catch(() => null)
  if (!response.ok || !result) {
    const code = result?.error?.code
    if (code === "CSRF_INVALID" || code === "AUTH_REQUIRED") csrf = null
    const error = new Error(result?.error?.message || "Server tidak merespons dengan benar.")
    error.code = code
    error.status = response.status
    throw error
  }
  if (path === "/session") csrf = null
  return result
}

export async function fetchAll(path) {
  const items = []
  for (let page = 1; ; page++) {
    const sep = path.includes("?") ? "&" : "?"
    const result = await api(`${path}${sep}per_page=100&page=${page}`)
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) return items
  }
}

export function resetCsrf() {
  csrf = null
}
