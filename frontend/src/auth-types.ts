export type UserRole = 'admin' | 'viewer'

export interface UserProfile {
  id: number
  username: string
  role: UserRole
  is_active: boolean
  created_at: string
}
