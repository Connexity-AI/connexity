import { cache } from 'react';

import { WorkspacesService } from '@/client/sdk.gen';

import type { WorkspacePublic } from '@/client/types.gen';

/** The person's workspaces, read once per request for every layout and page that asks. */
export const readWorkspaces = cache(async (): Promise<WorkspacePublic[]> => {
  const { data } = await WorkspacesService.listWorkspaces();
  if (!data) throw new Error('The workspaces could not be loaded.');
  return data;
});
