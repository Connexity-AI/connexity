'use client';

import { useParams } from 'next/navigation';

/** The workspace of the page, the first segment of its path, for its links. */
export const useWorkspaceId = (): string => {
  const { workspace } = useParams<{ workspace: string }>();
  return workspace;
};
