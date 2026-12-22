export interface SecretStoreLike {
  get(key: string): Thenable<string | undefined> | Promise<string | undefined>
  store(key: string, value: string): Thenable<void> | Promise<void>
  delete(key: string): Thenable<void> | Promise<void>
}

export const JWT_SECRET_KEY = 'agnes.operatorlab.jwt'
export const USER_EMAIL_SECRET_KEY = 'agnes.operatorlab.userEmail'

export function isSecureBackendUrl(rawUrl: string): { ok: boolean; normalized: string; reason?: string } {
  const trimmed = rawUrl.trim().replace(/\/+$/, '')
  let parsed: URL
  try {
    parsed = new URL(trimmed)
  } catch {
    return { ok: false, normalized: trimmed, reason: 'Invalid backend URL.' }
  }
  const isLocal = parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost' || parsed.hostname === '::1'
  if (parsed.protocol === 'https:' || (parsed.protocol === 'http:' && isLocal)) {
    return { ok: true, normalized: trimmed }
  }
  return {
    ok: false,
    normalized: trimmed,
    reason: 'Remote OperatorLab backend URLs must use HTTPS.',
  }
}

export class AuthService {
  constructor(private readonly secrets: SecretStoreLike) {}

  async getToken(): Promise<string | undefined> {
    return await this.secrets.get(JWT_SECRET_KEY)
  }

  async getEmail(): Promise<string | undefined> {
    return await this.secrets.get(USER_EMAIL_SECRET_KEY)
  }

  async saveSession(token: string, email: string): Promise<void> {
    await this.secrets.store(JWT_SECRET_KEY, token)
    await this.secrets.store(USER_EMAIL_SECRET_KEY, email)
  }

  async clearSession(): Promise<void> {
    await this.secrets.delete(JWT_SECRET_KEY)
    await this.secrets.delete(USER_EMAIL_SECRET_KEY)
  }

  async isSignedIn(): Promise<boolean> {
    const token = await this.getToken()
    return typeof token === 'string' && token.length > 0
  }
}
