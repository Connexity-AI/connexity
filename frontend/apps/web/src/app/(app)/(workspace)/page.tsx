import { redirect } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { readWorkspaces } from '@/lib/workspaces';

/**
 * Where a signed-in person lands: Work of the workspace they opened last, where onboarding is the
 * first rows of the list (docs-internal/work.md decisions 20 and 21;
 * plans/2026-11-16-onboarding-on-work.md). With that one gone, the first one.
 */
const HomePage = async () => {
  const workspaces = await readWorkspaces();
  const last = workspaces.find((w) => w.opened_last) ?? workspaces[0];
  // The layout shows the empty state before this page when there is none.
  if (!last) return null;
  redirect(UrlGenerator.work(last.id));
};

export default HomePage;
