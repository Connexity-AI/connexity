/** The backend's header that names the workspace of a request (backend/app/api/deps.py). */
export const WORKSPACE_HEADER = 'X-Workspace-Id';

const WORKSPACE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** The workspace first in a path, as written there; none for a page without one. */
export const workspaceInPath = (pathname: string): string | undefined => {
  const segment = pathname.split('/')[1] ?? '';
  return WORKSPACE_ID.test(segment) ? segment : undefined;
};
