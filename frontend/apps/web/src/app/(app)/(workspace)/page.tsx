import { redirect } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { readWorkspaces } from '@/lib/workspaces';

/**
 * Where a signed-in person lands: Work of the open workspace, where onboarding is the
 * first rows of the list (docs-internal/work.md decisions 20 and 21;
 * plans/2026-11-16-onboarding-on-work.md). With none open, the first one, which its
 * path then opens (plans/2026-11-29-link-opens-workspace.md).
 */
const HomePage = async () => {
  const workspaces = await readWorkspaces();
  const open = workspaces.find((w) => w.is_open) ?? workspaces[0];
  // The layout shows the empty state before this page when there is none.
  if (!open) return null;
  redirect(UrlGenerator.work(open.id));
};

export default HomePage;
