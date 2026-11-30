import { notFound } from 'next/navigation';

import { readWorkspaces } from '@/lib/workspaces';

import type { FC, ReactNode } from 'react';

interface Props {
  children: ReactNode;
  params: Promise<{ workspace: string }>;
}

/**
 * One workspace's pages, the workspace first in their path
 * (plans/2026-11-29-link-opens-workspace.md), named on every request the page makes. A
 * workspace the person cannot
 * reach, or that does not exist, is the 404 page, which says neither.
 */
const WorkspaceLayout: FC<Props> = async ({ children, params }) => {
  const { workspace } = await params;
  const found = (await readWorkspaces()).find((w) => w.id === workspace);
  if (!found) notFound();
  return children;
};

export default WorkspaceLayout;
