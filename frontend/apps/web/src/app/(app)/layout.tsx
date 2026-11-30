import { cookies, headers } from 'next/headers';
import { redirect } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { sessionWorkspaceId } from '@/lib/session';
import { WORKSPACE_HEADER } from '@/lib/workspace-path';
import { listWorkspaces } from '@/actions/workspaces';
import { BillingStripe } from '@/components/shell/billing-stripe';
import Sidebar from '@/components/shell/sidebar';
import { WorkspaceDeleted } from '@/components/shell/workspace-deleted';
import { BillingService, ReadinessService, UsersService, WorkService } from '@/client/sdk.gen';
import { AUTH_COOKIE } from '@/constants/auth';

import type { MoneyPublic, UserPublic } from '@/client/types.gen';
import type { FC, ReactNode } from 'react';

async function getAuthenticatedUser(): Promise<UserPublic | undefined> {
  try {
    const result = await UsersService.readUserMe();
    return result.data ?? undefined;
  } catch {
    return undefined;
  }
}

/** What waits for the person on Work, the same number as the page; none when unread. */
async function waitingWork(workspace: string | undefined): Promise<number | undefined> {
  if (!workspace) return undefined;
  try {
    const result = await WorkService.readWorkCounts({
      headers: { [WORKSPACE_HEADER]: workspace },
    });
    return result.data?.waiting;
  } catch {
    return undefined;
  }
}

/** Setup completeness for the sidebar's ring; none when it cannot be read. */
async function readinessPercent(workspace: string | undefined): Promise<number | undefined> {
  if (!workspace) return undefined;
  try {
    const result = await ReadinessService.readReadiness({
      headers: { [WORKSPACE_HEADER]: workspace },
    });
    return result.data?.percent;
  } catch {
    return undefined;
  }
}

/** What the agency has left; none where paying is not set up or it cannot be read. */
async function agencyMoney(agencyId: string | undefined): Promise<MoneyPublic | undefined> {
  if (!agencyId) return undefined;
  try {
    const result = await BillingService.readStatus({ path: { agency_id: agencyId } });
    return result.data ?? undefined;
  } catch {
    return undefined;
  }
}

interface Props {
  children: ReactNode;
}

/** The app shell: the sidebar and the page frame beside it. */
const AppLayout: FC<Props> = async ({ children }) => {
  const currentUser = await getAuthenticatedUser();

  if (!currentUser) redirect(UrlGenerator.login());

  const workspaces = await listWorkspaces();

  // A session stays valid after its workspace is deleted while the person reaches
  // another one. That workspace is no longer in their list: say so, once, in full.
  const openedIn = sessionWorkspaceId((await cookies()).get(AUTH_COOKIE)?.value);
  const last = workspaces.find((w) => w.opened_last) ?? workspaces[0];
  if (openedIn && last && !workspaces.some((w) => w.id === openedIn))
    return <WorkspaceDeleted workspace={{ id: last.id, name: last.name }} />;
  // The path's workspace; on a page without one, the workspace opened last.
  const named = (await headers()).get(WORKSPACE_HEADER);
  const workspace = workspaces.find((w) => w.id === named) ?? last;
  const [waiting, readiness, money] = await Promise.all([
    waitingWork(workspace?.id),
    readinessPercent(workspace?.id),
    agencyMoney(workspace?.agency_id),
  ]);

  return (
    <div className="flex min-h-screen w-full bg-surface-0">
      <Sidebar
        user={currentUser}
        workspaces={workspaces}
        workspace={workspace}
        waitingWork={waiting}
        readiness={readiness}
        balanceLowDays={money?.state === 'low' ? (money.days_left ?? undefined) : undefined}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {money && <BillingStripe money={money} />}
        <main className="min-w-0 flex-1 px-8 pt-6 pb-12">{children}</main>
      </div>
    </div>
  );
};

export default AppLayout;
