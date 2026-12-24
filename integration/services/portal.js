export function sessionError(code) {
  if (code === "AUTH_REQUIRED") window.dispatchEvent(new Event("qdemic-expired"));
}

export async function allLogs(adapter, filters) {
  const result = [];
  for (let page = 1; ; page++) {
    const data = await adapter.adminLogs({ ...filters, page });
    result.push(...data.items);
    if (!data.items.length || result.length >= data.total) return result;
  }
}
