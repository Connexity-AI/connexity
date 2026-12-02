import Link from 'next/link';
import { notFound } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { cn } from '@workspace/ui/lib/utils';

import { listWorkspaces } from '@/actions/workspaces';
import { BillingView } from '@/components/agency/billing-view';
import { MembersView } from '@/components/agency/members-view';
import { SlackView } from '@/components/agency/slack-view';
import { WorkspacesView } from '@/components/agency/workspaces-view';
import ErrorBoundarySuspense from '@/components/common/error-boundary-suspense';
import { AgenciesService, BillingService, SlackService } from '@/client/sdk.gen';
import { getApiErrorMessage } from '@/utils/error';

import type { SlackNotice } from '@/components/agency/slack-view';
import type { FC } from 'react';

type Section = 'members' | 'billing' | 'workspaces' | 'slack';
const SECTIONS = [
  { key: 'members', label: 'Members', href: UrlGenerator.agency() },
  { key: 'billing', label: 'Billing', href: UrlGenerator.agency('billing') },
  { key: 'workspaces', label: 'Workspaces', href: UrlGenerator.agency('workspaces') },
  { key: 'slack', label: 'Slack', href: UrlGenerator.agency('slack') },
] as const;

const PERIODS = ['this', 'last', '30d'] as const;

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The agency of the workspace the person opened last. */
const AgencySettings: FC<{
  section: Section;
  justPaid: boolean;
  period?: string;
  topUpSession?: string;
  slackNotice: SlackNotice;
  slackConnection: string | null;
}> = async ({ section, justPaid, period, topUpSession, slackNotice, slackConnection }) => {
  const last = (await listWorkspaces()).find((w) => w.opened_last);
  // With none, the agency the person is an Admin of.
  const agencyId =
    last?.agency_id ??
    (await AgenciesService.listAgencies()).data?.find((a) => a.role === 'admin')?.id;
  if (!agencyId) notFound();
  const path = { agency_id: agencyId };
  // Back from Stripe after adding funds: credit it before Billing is read, so the
  // balance below already has it. Asking again changes nothing.
  const topUp =
    section === 'billing' && topUpSession
      ? await BillingService.confirmTopUp({ path, body: { session_id: topUpSession } })
      : undefined;
  const [{ data: agency }, { data: table }, billing, slack] = await Promise.all([
    AgenciesService.readAgency({ path }),
    section === 'workspaces'
      ? AgenciesService.readWorkspaces({ path })
      : Promise.resolve({ data: undefined }),
    section === 'billing' ? BillingService.readBilling({ path }) : Promise.resolve(undefined),
    section === 'slack' ? SlackService.readSlack({ path }) : Promise.resolve(undefined),
  ]);
  // What is left and what was used: read only for an Admin, whom Billing answered.
  const [money, usage] = billing?.data
    ? await Promise.all([
        BillingService.readStatus({ path }),
        BillingService.readUsage({
          path,
          query: { period: PERIODS.find((p) => p === period) },
        }),
      ])
    : [undefined, undefined];
  if (!agency) throw new Error('The agency could not be loaded.');
  if (section === 'workspaces' && !table) throw new Error('The workspaces could not be loaded.');

  return (
    <div className="flex max-w-[1120px] flex-col gap-6">
      <div className="flex min-h-10 flex-col justify-center">
        <h1 className="m-0 text-title font-medium text-ink">Agency settings</h1>
        <span className="text-label text-ink-secondary">
          {agency.name} ·{' '}
          {agency.workspaces.length === 0
            ? 'No workspaces'
            : plural(agency.workspaces.length, 'workspace', 'workspaces')}
        </span>
      </div>
      <div className="grid grid-cols-1 items-start gap-8 md:grid-cols-[176px_minmax(0,1fr)]">
        <nav aria-label="Agency sections" className="flex flex-col gap-0.5">
          {SECTIONS.filter(
            ({ key }) =>
              (key !== 'billing' || agency.billing) &&
              // Slack is for Admins, where it is set up.
              (key !== 'slack' || (agency.slack && agency.role === 'admin'))
          ).map(({ key, label, href }) => (
            <Link
              key={key}
              href={href}
              aria-current={key === section ? 'page' : undefined}
              className={cn(
                'flex h-9 items-center rounded-md px-3 no-underline',
                key === section ? 'bg-wash text-ink' : 'text-ink-secondary hover:bg-wash'
              )}
            >
              {label}
            </Link>
          ))}
        </nav>
        {table ? (
          <WorkspacesView agencyId={agency.id} table={table} />
        ) : slack?.data ? (
          <SlackView
            agencyId={agency.id}
            section={slack.data}
            notice={slackNotice}
            justConnected={slackNotice === 'connected' ? slackConnection : null}
          />
        ) : slack ? (
          <span className="text-ink-secondary">{getApiErrorMessage(slack.error)}</span>
        ) : billing?.data ? (
          <BillingView
            agencyId={agency.id}
            billing={billing.data}
            justPaid={justPaid}
            money={money?.data ?? null}
            usage={usage?.data ?? null}
            topUp={topUp?.data ?? null}
          />
        ) : billing ? (
          // Members are refused with the sentence that names the Admins.
          <span className="text-ink-secondary">{getApiErrorMessage(billing.error)}</span>
        ) : (
          <MembersView agency={agency} />
        )}
      </div>
    </div>
  );
};

interface PageProps {
  searchParams: Promise<{
    section?: string;
    checkout?: string;
    period?: string;
    topup?: string;
    slack?: string;
    connection?: string;
  }>;
}

/**
 * Agency settings (designs/screens/Connexity Agency.dc.html): Members, Billing where
 * paying is set up, Workspaces, and Slack for Admins where Slack is set up. Billing shows the subscription, card and billing
 * details; its balance, usage and invoices come with their own features (CLAUDE.md
 * rule 14).
 */
const AgencyPage: FC<PageProps> = async ({ searchParams }) => {
  const params = await searchParams;
  const section: Section =
    params.section === 'workspaces' || params.section === 'billing' || params.section === 'slack'
      ? params.section
      : 'members';
  // Where Slack sent the Admin back after connecting.
  const slackNotice: SlackNotice =
    params.slack === 'connected' || params.slack === 'cancelled' || params.slack === 'failed'
      ? params.slack
      : null;
  return (
    <ErrorBoundarySuspense fallback={null}>
      <AgencySettings
        section={section}
        justPaid={params.checkout === 'done'}
        period={params.period}
        topUpSession={params.topup}
        slackNotice={slackNotice}
        slackConnection={params.connection ?? null}
      />
    </ErrorBoundarySuspense>
  );
};

export default AgencyPage;
