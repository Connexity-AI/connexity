import { NextResponse } from 'next/server';

import { sessionCookie, sessionWorkspaceId } from '@/lib/session';
import { WORKSPACE_HEADER, workspaceInPath } from '@/lib/workspace-path';
import { AUTH_COOKIE } from '@/constants/auth';
import { getPublicEnv } from '@/config/process-env';

import type { NextRequest } from 'next/server';

const OPEN_TIMEOUT_MS = 5000;

interface Opened {
  access_token: string;
  expires: number;
}

/**
 * Remember the workspace as the one opened last, with a session that names it; none when
 * the person cannot reach it.
 */
const openWorkspace = async (token: string, workspace: string): Promise<Opened | undefined> => {
  const { API_URL } = getPublicEnv();
  try {
    const response = await fetch(`${API_URL}/api/v1/workspaces/${workspace}/open`, {
      method: 'POST',
      headers: { Cookie: `${AUTH_COOKIE}=${token}` },
      // A slow backend never holds the page: the workspace is then only not remembered.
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
 * A page of a workspace has the workspace first in its path. This names it on the page's
 * request, so everything the page asks the backend for is that workspace's
 * (plans/2026-11-30-request-names-workspace.md). Server actions post to the page's path
 * and pass here too.
 *
 * When the session names another workspace, it also remembers this one as opened last.
 * The page renders in this same request with the new token, so nothing redirects. A
 * workspace the person cannot reach is the workspace layout's 404 page.
 */
export const proxy = async (request: NextRequest): Promise<NextResponse> => {
  const segment = workspaceInPath(request.nextUrl.pathname);
  const headers = new Headers(request.headers);
  // Only the path names a page's workspace.
  headers.delete(WORKSPACE_HEADER);
  if (!segment) return NextResponse.next({ request: { headers } });
  // Ids are lower case; one typed in upper case goes to its own path.
  const workspace = segment.toLowerCase();
  if (segment !== workspace) {
    const url = request.nextUrl.clone();
    url.pathname = `/${workspace}${url.pathname.slice(segment.length + 1)}`;
    return NextResponse.redirect(url);
  }
  headers.set(WORKSPACE_HEADER, workspace);

  const token = request.cookies.get(AUTH_COOKIE)?.value;
  // Not signed in: the app layout sends the person to sign in.
  if (!token || sessionWorkspaceId(token) === workspace)
    return NextResponse.next({ request: { headers } });

  const opened = await openWorkspace(token, workspace);
  if (!opened) return NextResponse.next({ request: { headers } });

  request.cookies.set(AUTH_COOKIE, opened.access_token);
  headers.set('cookie', request.headers.get('cookie') ?? '');
  const response = NextResponse.next({ request: { headers } });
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
