export type AccessTokenClaims = {
  sub: string
  gym_id?: string
  exp: number
}

function decodeBase64Url(value: string) {
  const padded = value.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(value.length / 4) * 4, '=')
  return atob(padded)
}

export function decodeAccessToken(token: string): AccessTokenClaims | null {
  try {
    const segment = token.split('.')[1]
    if (!segment) return null
    const payload = JSON.parse(decodeBase64Url(segment)) as Partial<AccessTokenClaims>
    if (!payload.sub || typeof payload.exp !== 'number') {
      return null
    }
    return {
      sub: payload.sub,
      gym_id: payload.gym_id,
      exp: payload.exp,
    }
  } catch {
    return null
  }
}

export function isTokenExpired(token: string, now = Date.now()) {
  const claims = decodeAccessToken(token)
  if (!claims) return true
  return claims.exp * 1000 <= now
}
