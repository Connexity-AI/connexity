import { UrlGenerator } from '@/common/url-generator/url-generator';

import { Brand } from '@/components/common/brand';

import type { FC } from 'react';

interface Props {
  /** A workspace the person still reaches. */
  workspace: { id: string; name: string };
}

/**
 * What a person sees when the workspace their session was opened in has been deleted
 * (designs/screens/Connexity Workspace Deleting.dc.html). The link opens another
 * workspace with a full load, whose path gives them a session there (`src/proxy.ts`).
 */
export const WorkspaceDeleted: FC<Props> = ({ workspace }) => (
  <div className="flex min-h-screen w-full flex-col bg-surface-0 text-ink">
    <div className="flex-none px-8 py-6">
      <Brand />
    </div>
    <main className="flex flex-1 items-center justify-center px-6 pb-32">
      <div role="status" className="flex flex-col items-center gap-2 text-center">
        <p className="m-0 text-heading">This workspace is being deleted.</p>
        <a
          href={UrlGenerator.work(workspace.id)}
          className="text-body text-ink-secondary underline hover:opacity-80"
        >
          Go to {workspace.name}
        </a>
      </div>
    </main>
  </div>
);

export default WorkspaceDeleted;
