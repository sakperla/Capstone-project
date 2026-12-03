async function request(path, options) {
  let response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new Error('Unable to connect to the backend. Check that the server is running.')
  }
  if (!response.ok) {
    let detail
    try {
      detail = (await response.json()).detail
    } catch {
      detail = null
    }
    if (response.status === 409) throw new Error(typeof detail === 'string' ? detail : 'A device with this ID already exists.')
    if (response.status === 422) {
      const message = Array.isArray(detail) ? detail.map((item) => `${item.loc?.at(-1) || 'Field'}: ${item.msg}`).join(' ') : 'Check the device details and try again.'
      throw new Error(message)
    }
    throw new Error(response.status >= 500 ? 'Unable to connect to the backend. Check that the server is running.' : (typeof detail === 'string' ? detail : 'The request could not be completed.'))
  }
  return response.json()
}

export async function getDashboard(filters = {}) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value)
  }
  const query = params.toString()
  const [devices, summary] = await Promise.all([request(`/devices${query ? `?${query}` : ''}`), request('/devices/summary')])
  return { devices, summary }
}

export function registerDevice(device) {
  return request('/devices', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(device) })
}