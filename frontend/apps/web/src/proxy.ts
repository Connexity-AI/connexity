import { NextResponse } from 'next/server';

import { sessionCookie, sessionWorkspaceId } from '@/lib/session';
import { AUTH_COOKIE } from '@/constants/auth';
import { getPublicEnv } from '@/config/process-env';

import type { NextRequest } from 'next/server';

const WORKSPACE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const OPEN_TIMEOUT_MS = 5000;

interface Opened {
  access_token: string;
  expires: number;
}

/** Open the workspace for this session; none when the person cannot reach it. */
const openWorkspace = async (token: string, workspace: string): Promise<Opened | undefined> => {
  const { API_URL } = getPublicEnv();
  try {
    const response = await fetch(`${API_URL}/api/v1/workspaces/${workspace}/open`, {
      method: 'POST',
      headers: { Cookie: `${AUTH_COOKIE}=${token}` },
      // A slow backend never holds the page: it falls through, and the layout opens it.
      signal: AbortSignal.timeout(OPEN_TIMEOUT_MS),
    });
    if (!response.ok) return undefined;
    const body = (await response.json()) as Partial<Opened>;
    if (typeof body.access_token !== 'string' || typeof body.expires !== 'number') return undefined;
    return { access_token: body.access_token, expires: body.expires };
  } catch {
    return undefined;
  }
};

/**
 * A page of a workspace has the workspace first in its path
 * (plans/2026-11-29-link-opens-workspace.md). When the path names another workspace
 * than the session's open one, open it first, so the page renders in the workspace its
 * link is about. The open workspace is the person's, for every tab (decided 2026-11-12).
 *
 * The page renders in this same request with the new token, so nothing redirects and
 * nothing can loop. When it is not opened here, the workspace layout decides: a
 * workspace the person cannot reach is the 404 page, and one they can is opened there.
 */
export const proxy = async (request: NextRequest): Promise<NextResponse> => {
  const segment = request.nextUrl.pathname.split('/')[1] ?? '';
  if (!WORKSPACE_ID.test(segment)) return NextResponse.next();
  // Ids are lower case; one typed in upper case goes to its own path.
  const workspace = segment.toLowerCase();
  if (segment !== workspace) {
    const url = request.nextUrl.clone();
    url.pathname = `/${workspace}${url.pathname.slice(segment.length + 1)}`;
    return NextResponse.redirect(url);
  }

  const token = request.cookies.get(AUTH_COOKIE)?.value;
  // Not signed in: the app layout sends the person to sign in.
  if (!token || sessionWorkspaceId(token) === workspace) return NextResponse.next();

  const opened = await openWorkspace(token, workspace);
  if (!opened) return NextResponse.next();

  request.cookies.set(AUTH_COOKIE, opened.access_token);
  const response = NextResponse.next({ request: { headers: request.headers } });
  const { NODE_ENV } = getPublicEnv();
  response.cookies.set(
    sessionCookie(opened.access_token, opened.expires, NODE_ENV === 'production')
  );
  return response;
};

export const config = {
  // Pages only: not the API routes, Next's own files or static files.
  matcher: ['/((?!api/|_next/|.*\\..*).*)'],
};
