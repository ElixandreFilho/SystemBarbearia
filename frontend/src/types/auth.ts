export type UserRole = 'ADMIN' | 'CUSTOMER'

export interface User {
  id: string
  full_name: string
  email: string | null
  phone: string | null
  username: string | null
  role: UserRole
  is_active: boolean
  avatar_id: string | null
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

/** A senha era provisória: antes de entrar, a pessoa cria a própria. */
export interface PasswordChangeRequired {
  password_change_token: string
}
