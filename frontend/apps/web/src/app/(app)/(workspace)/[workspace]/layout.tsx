import { notFound } from 'next/navigation';

import { OpenWorkspace } from '@/components/shell/open-workspace';
import { readWorkspaces } from '@/lib/workspaces';

import type { FC, ReactNode } from 'react';

interface Props {
  children: ReactNode;
  params: Promise<{ workspace: string }>;
}

/**
 * One workspace's pages, the workspace first in their path
 * (plans/2026-11-29-link-opens-workspace.md). `src/proxy.ts` has already opened the
 * path's workspace when it is another of the person's. A workspace the person cannot
 * reach, or that does not exist, is the 404 page, which says neither.
 */
const WorkspaceLayout: FC<Props> = async ({ children, params }) => {
  const { workspace } = await params;
  const found = (await readWorkspaces()).find((w) => w.id === workspace);
  if (!found) notFound();
  // Reachable, yet another one is open: the person switched elsewhere, on another
  // device or in between. Open it again; never show one workspace's data under another's
  // path.
  if (!found.is_open) return <OpenWorkspace workspace={workspace} />;
  return children;
};

export default WorkspaceLayout;
