'use server';

import { setSessionCookie } from '@/actions/auth';
import { WorkspacesService } from '@/client/sdk.gen';
import { isSuccessApiResult } from '@/utils/api';

import type { WorkspacePublic } from '@/client/types.gen';
import type { ApiResult } from '@/types/api';

export const listWorkspaces = async (): Promise<WorkspacePublic[]> => {
  const result = await WorkspacesService.listWorkspaces();
  return result.data ?? [];
};

/** Remember a workspace as the one opened last, and swap the session cookie to match. */
export const openWorkspaceAction = async (workspaceId: string): Promise<ApiResult> => {
  const apiResponse = await WorkspacesService.openWorkspace({
    path: { workspace_id: workspaceId },
  });
  const { response: _, ...result } = apiResponse;

  if (isSuccessApiResult(result))
    await setSessionCookie(result.data.access_token, result.data.expires);
  return result;
};

/** Create a workspace in the agency; with none named, in the one the backend picks. */
export const createWorkspaceAction = async (
  name: string,
  agencyId?: string
): Promise<ApiResult<WorkspacePublic>> => {
  const apiResponse = await WorkspacesService.createWorkspace({
    body: { name, agency_id: agencyId },
  });
  const { response: _, ...result } = apiResponse;
  return result;
};
