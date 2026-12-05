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

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message)
  }
}

export function createApiClient(token?: string, signal?: AbortSignal, onUnauthorized?: () => void) {
async function request(path: string, options?: RequestInit): Promise<unknown> {
  if (!path.startsWith('/') || path.startsWith('//')) throw new Error('Invalid API path.')
  const headers = new Headers(options?.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...options, headers, signal, redirect: 'error', credentials: 'omit' })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error('Unable to connect to the backend. Check that the server is running.')
  }
  if (!response.ok) {
    if (response.status === 401 && token && !signal?.aborted) onUnauthorized?.()
    const message = response.status === 401 ? 'Your session is invalid or has expired.'
      : response.status === 403 ? 'You do not have permission to perform this action.'
      : response.status === 409 ? 'A device with this ID already exists.'
      : response.status === 422 ? 'Check the submitted details and try again.'
      : response.status >= 500 ? 'The backend could not complete the request.'
      : 'The request could not be completed.'
    throw new ApiError(response.status, message)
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

async function getDashboard(filters: DeviceFilters): Promise<DashboardData> {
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

async function registerDevice(device: DeviceInput): Promise<void> {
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

async function getDeviceAnalytics(): Promise<DeviceAnalytics> {
  const result = await request('/analytics/devices')
  if (!isAnalytics(result)) throw new Error('The backend returned invalid analytics data.')
  return result
}

async function updateDeviceStatus(deviceId: string, status: DeviceStatus): Promise<void> {
  await request(`/devices/${encodeURIComponent(deviceId)}/status`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status }),
  })
}

async function login(username: string, password: string): Promise<string> {
  const result = await request('/auth/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }),
  })
  if (!isRecord(result) || typeof result.access_token !== 'string' || !result.access_token || result.token_type !== 'bearer') {
    throw new Error('The backend returned an invalid login response.')
  }
  return result.access_token
}

async function getProfile(): Promise<UserProfile> {
  const result = await request('/auth/me')
  if (!isRecord(result) || typeof result.id !== 'number' || typeof result.username !== 'string'
    || (result.role !== 'admin' && result.role !== 'viewer') || result.is_active !== true
    || typeof result.created_at !== 'string') {
    throw new Error('The backend returned an invalid user profile.')
  }
  return { id: result.id, username: result.username, role: result.role, is_active: result.is_active, created_at: result.created_at }
}

return { login, getProfile, getDashboard, registerDevice, updateDeviceStatus, getDeviceAnalytics }
}
import type { UserProfile } from './auth-types'
