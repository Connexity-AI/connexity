'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

import { openWorkspaceAction } from '@/actions/workspaces';
import { isSuccessApiResult } from '@/utils/api';

import type { FC } from 'react';

/**
 * Opens the path's workspace, then shows the page again. For a session whose cookie
 * still names this workspace while another one is open, for example after the person
 * switched on another device: `src/proxy.ts` cannot see that, and the page must never
 * show one workspace's data under another's path.
 */
export const OpenWorkspace: FC<{ workspace: string }> = ({ workspace }) => {
  const router = useRouter();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    void openWorkspaceAction(workspace).then((result) => {
      if (!live) return;
      if (isSuccessApiResult(result)) router.refresh();
      else setFailed(true);
    });
    return () => {
      live = false;
    };
  }, [workspace, router]);

  if (failed) throw new Error('The workspace could not be opened.');
  return null;
};
