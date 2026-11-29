import { AUTH_COOKIE } from '@/constants/auth';

/**
 * The workspace a session token was opened in (its `cid`), read for routing and display
 * only: the backend checks the token itself on every request.
 */
export const sessionWorkspaceId = (token: string | undefined): string | undefined => {
  try {
    const part = (token?.split('.')[1] ?? '').replace(/-/g, '+').replace(/_/g, '/');
    const payload: unknown = JSON.parse(atob(part));
    const cid = (payload as { cid?: unknown } | null)?.cid;
    return typeof cid === 'string' ? cid : undefined;
  } catch {
    return undefined;
  }
};

/** The HttpOnly session cookie for a token from the backend (`expires` in Unix seconds). */
export const sessionCookie = (accessToken: string, expires: number, production: boolean) => ({
  name: AUTH_COOKIE,
  value: accessToken,
  expires: new Date(Number(expires) * 1000),
  httpOnly: true,
  secure: production,
  path: '/',
  sameSite: 'lax' as const,
  domain: undefined,
});
