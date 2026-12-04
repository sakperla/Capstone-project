export type DeviceType = 'router' | 'switch' | 'server'
export type DeviceStatus = 'online' | 'offline'

export interface Device {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

export interface DeviceFilters {
  search: string
  status: string
  device_type: string
}

export interface DeviceInput {
  device_id: string
  name: string
  device_type: string
  ip_address: string
}

export interface DashboardData {
  devices: Device[]
  summary: {
    total_devices: number
    online_count: number
    offline_count: number
  }
}

export interface DeviceAnalytics {
  total_devices: number
  online_devices: number
  offline_devices: number
  online_network_devices: number
  counts_by_type_and_status: { device_type: DeviceType, status: DeviceStatus, count: number }[]
  total_alerts: number
  alert_counts_per_device: { device_id: string, alert_count: number }[]
  repeated_alert_devices: { device_id: string, alert_count: number }[]
  latest_alerts: { device_id: string, message: string, timestamp: string }[]
}

async function request(path: string, options?: RequestInit): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, options)
  } catch {
    throw new Error('Unable to connect to the backend. Check that the server is running.')
  }
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = typeof body === 'object' && body !== null && 'detail' in body ? body.detail : null
    } catch {
      detail = null
    }
    if (response.status === 409) throw new Error(typeof detail === 'string' ? detail : 'A device with this ID already exists.')
    if (response.status === 422) {
      const message = Array.isArray(detail)
        ? detail.map((item: { loc?: (string | number)[], msg: string }) => `${item.loc?.at(-1) || 'Field'}: ${item.msg}`).join(' ')
        : 'Check the device details and try again.'
      throw new Error(message)
    }
    throw new Error(response.status >= 500 ? 'Unable to connect to the backend. Check that the server is running.' : (typeof detail === 'string' ? detail : 'The request could not be completed.'))
  }
  return response.json()
}

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  return 'device_id' in value && typeof value.device_id === 'string'
    && 'name' in value && typeof value.name === 'string'
    && 'device_type' in value && (value.device_type === 'router' || value.device_type === 'switch' || value.device_type === 'server')
    && 'ip_address' in value && typeof value.ip_address === 'string'
    && 'status' in value && (value.status === 'online' || value.status === 'offline')
}

async function getDevices(query = ''): Promise<Device[]> {
  const result = await request(`/devices${query}`)
  if (!Array.isArray(result) || !result.every(isDevice)) {
    throw new Error('The backend returned an invalid device list.')
  }
  return result
}

export async function getDashboard(filters: DeviceFilters): Promise<DashboardData> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value)
  }
  const query = params.toString()
  const allDevices = await getDevices()
  const devices = query ? await getDevices(`?${query}`) : allDevices
  return {
    devices,
    summary: {
      total_devices: allDevices.length,
      online_count: allDevices.filter((device) => device.status === 'online').length,
      offline_count: allDevices.filter((device) => device.status === 'offline').length,
    },
  }
}

export async function registerDevice(device: DeviceInput): Promise<void> {
  await request('/devices', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(device) })
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isAlertCount(value: unknown): value is DeviceAnalytics['alert_counts_per_device'][number] {
  return isRecord(value) && typeof value.device_id === 'string' && isCount(value.alert_count)
}

function isAnalytics(value: unknown): value is DeviceAnalytics {
  return isRecord(value)
    && isCount(value.total_devices) && isCount(value.online_devices) && isCount(value.offline_devices)
    && isCount(value.online_network_devices) && isCount(value.total_alerts)
    && Array.isArray(value.counts_by_type_and_status)
    && value.counts_by_type_and_status.every((group: unknown) =>
      isRecord(group)
      && (group.device_type === 'router' || group.device_type === 'switch' || group.device_type === 'server')
      && (group.status === 'online' || group.status === 'offline') && isCount(group.count))
    && Array.isArray(value.alert_counts_per_device) && value.alert_counts_per_device.every(isAlertCount)
    && Array.isArray(value.repeated_alert_devices) && value.repeated_alert_devices.every(isAlertCount)
    && Array.isArray(value.latest_alerts)
    && value.latest_alerts.every((alert: unknown) =>
      isRecord(alert) && typeof alert.device_id === 'string'
      && typeof alert.message === 'string' && typeof alert.timestamp === 'string')
}

export async function getDeviceAnalytics(): Promise<DeviceAnalytics> {
  const result = await request('/analytics/devices')
  if (!isAnalytics(result)) throw new Error('The backend returned invalid analytics data.')
  return result
}
