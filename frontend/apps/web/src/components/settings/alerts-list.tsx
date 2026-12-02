'use client';

import { useEffect, useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { ArrowRight, Ellipsis, Info, TriangleAlert } from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';
import { cn } from '@workspace/ui/lib/utils';

import { deleteAlertAction, setAlertOnAction } from '@/actions/alerts';
import { lastSent } from '@/components/settings/alert-format';

import type { AlertRowPublic, AlertsPagePublic } from '@/client/types.gen';
import type { FC } from 'react';

const ASK = 'Set up Connexity alerts for critical issues.';
const GONE = 'No Slack is connected for this workspace';
const CARD = 'rounded-xl border border-hairline bg-surface-1';
const H2 = 'm-0 text-body font-medium';

/** Each row's meta line: always shown, under any warning (the design's `a.meta`). */
const meta = (alert: AlertRowPublic) => {
  if (!alert.last_sent_at) return 'Nothing sent yet';
  if (!alert.enabled) return `Last sent ${lastSent(alert.last_sent_at)}`;
  return `Last sent ${lastSent(alert.last_sent_at)} · ${alert.sent_30d} in the last 30 days`;
};

/** What the person does about a missing Slack: a member asks, an admin connects. */
const ConnectSlack: FC<{ isAdmin: boolean; member: string }> = ({ isAdmin, member }) =>
  isAdmin ? (
    <Link
      href={UrlGenerator.agency('slack')}
      className="flex items-center gap-1.5 self-start font-medium text-ink no-underline"
    >
      Connect Slack in Agency settings
      <ArrowRight className="size-3.5" aria-hidden />
    </Link>
  ) : (
    <p className={cn('m-0', member)}>Ask an agency admin to connect Slack.</p>
  );

interface Props {
  workspace: string;
  page: AlertsPagePublic;
}

/**
 * Settings › Alerts (designs/screens/Connexity Settings.dc.html, the Alerts section;
 * states B1 list, B2 silent, B3 empty, B4 no Slack, and no Slack with alerts).
 */
export const AlertsList: FC<Props> = ({ workspace, page }) => {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [menu, setMenu] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const { alerts, slack, workspace_name: name } = page;
  const noSlackText = `Alerts send to Slack, and no Slack is connected for ${name} yet.`;
  const gone = !slack.connected;

  useEffect(() => {
    if (!menu) return;
    const close = (event: MouseEvent) => {
      if (!(event.target as Element).closest('[data-almenu]')) setMenu(null);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [menu]);

  const act = (run: () => Promise<{ ok: true } | { ok: false; message: string }>) => {
    setMenu(null);
    setFailure(null);
    startTransition(async () => {
      const result = await run();
      if (!result.ok) return setFailure(result.message);
      router.refresh();
    });
  };

  const copy = async () => {
    await navigator.clipboard.writeText(ASK);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const newAlert = () => router.push(UrlGenerator.newAlert(workspace));

  // B4: no Slack and no alerts.
  if (gone && alerts.length === 0) {
    return (
      <div className={cn(CARD, 'flex flex-col gap-2 px-6 py-5')}>
        <h2 className={H2}>Alerts</h2>
        <p className="m-0 text-pretty text-ink-secondary">{noSlackText}</p>
        <ConnectSlack isAdmin={slack.is_admin} member="text-ink" />
      </div>
    );
  }

  // B3: empty.
  if (alerts.length === 0) {
    return (
      <div className={cn(CARD, 'flex flex-col gap-4 px-6 py-5')}>
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 flex-col gap-1">
            <h2 className={H2}>Alerts</h2>
            <p className="m-0 max-w-[560px] text-pretty text-ink-secondary">
              An alert sends a Slack message when an issue is new, reopened or spiking. You choose
              which issues and which channels.
            </p>
          </div>
          <Button type="button" onClick={newAlert} className="flex-none rounded-lg">
            New alert
          </Button>
        </div>
        <div className="flex flex-col gap-1.5">
          <span className="text-label text-ink-secondary">Or ask your assistant</span>
          <div className="inline-flex max-w-full items-center gap-2 self-start rounded-lg border border-hairline bg-surface-0 py-[3px] pr-[3px] pl-2.5">
            <code className="min-w-0 truncate font-mono text-label text-ink">{ASK}</code>
            <button
              type="button"
              onClick={copy}
              className="h-[26px] flex-none cursor-pointer rounded-md border border-border-control bg-transparent px-2 text-label text-ink hover:bg-wash"
            >
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </div>
      </div>
    );
  }

  // B1 and B2, and the list while no Slack is connected.
  return (
    <div className="flex flex-col gap-4">
      <div className={CARD}>
        <div className="flex items-center justify-between gap-3 pt-4 pr-4 pb-3 pl-6">
          <div className="flex items-baseline gap-3">
            <h2 className={H2}>Alerts</h2>
            <span className="text-label text-ink-muted">Slack messages about issues</span>
          </div>
          {!gone && (
            <Button
              type="button"
              variant="primary-sm"
              onClick={newAlert}
              className="flex-none rounded-lg"
            >
              New alert
            </Button>
          )}
        </div>
        {gone && (
          <div
            role="status"
            className="flex items-start gap-2.5 border-t border-hairline bg-wash px-6 py-3.5"
          >
            <Info className="mt-0.5 size-4 flex-none text-ink-secondary" aria-hidden />
            <div className="flex min-w-0 flex-col gap-1">
              <p className="m-0 text-pretty text-ink">{noSlackText}</p>
              <ConnectSlack isAdmin={slack.is_admin} member="text-ink-secondary" />
            </div>
          </div>
        )}
        {alerts.map((alert) => {
          const reason = gone ? GONE : alert.cannot_deliver;
          const broken = alert.enabled && !!reason;
          return (
            <div
              key={alert.id}
              className="grid min-h-16 grid-cols-[minmax(0,1fr)_56px_32px] items-center gap-4 border-t border-hairline py-2.5 pr-4 pl-6"
            >
              <Link
                href={UrlGenerator.alert(workspace, alert.id)}
                className="flex min-w-0 flex-col gap-0.5 text-left text-ink no-underline"
              >
                <span
                  className={cn('text-pretty', alert.enabled ? 'text-ink' : 'text-ink-secondary')}
                >
                  {alert.sentence}
                </span>
                {reason && (
                  <span className="flex items-start gap-1.5 text-label text-warning">
                    <TriangleAlert className="mt-0.5 size-3.5 flex-none" aria-hidden />
                    <span>{reason}</span>
                  </span>
                )}
                {alert.state === 'silent' && (
                  <span className="text-label text-ink-secondary">
                    Silent while the issue is archived
                  </span>
                )}
                <span suppressHydrationWarning className="text-label text-ink-muted">
                  {meta(alert)}
                </span>
              </Link>
              <span className="flex">
                {alert.enabled ? (
                  <span
                    className={cn(
                      'inline-flex items-center gap-1.5 text-label',
                      broken ? 'text-warning' : 'text-ink-secondary'
                    )}
                  >
                    <span
                      className={cn('size-[7px] rounded-full', broken ? 'bg-warning' : 'bg-passed')}
                    />
                    On
                  </span>
                ) : (
                  <span className="text-label text-ink-muted">Off</span>
                )}
              </span>
              <div data-almenu="1" className="relative flex justify-end">
                <button
                  type="button"
                  aria-label="More"
                  aria-haspopup="menu"
                  onClick={() => setMenu((m) => (m === alert.id ? null : alert.id))}
                  className="flex size-8 cursor-pointer items-center justify-center rounded-lg border-0 bg-transparent p-0 text-ink-muted hover:bg-wash hover:text-ink"
                >
                  <Ellipsis className="size-4" aria-hidden />
                </button>
                {menu === alert.id && (
                  <div
                    role="menu"
                    className="absolute top-9 right-0 z-20 flex w-[180px] flex-col rounded-lg border border-hairline bg-surface-2 p-1 shadow-menu"
                  >
                    <button
                      type="button"
                      role="menuitem"
                      disabled={isPending}
                      onClick={() =>
                        act(() => setAlertOnAction(workspace, alert.id, !alert.enabled))
                      }
                      className="flex h-[34px] cursor-pointer items-center rounded-md border-0 bg-transparent px-2.5 text-left text-label text-ink hover:bg-wash"
                    >
                      {alert.enabled ? 'Turn off' : 'Turn on'}
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      disabled={isPending}
                      onClick={() => act(() => deleteAlertAction(workspace, alert.id))}
                      className="flex h-[34px] cursor-pointer items-center rounded-md border-0 bg-transparent px-2.5 text-left text-label text-critical hover:bg-wash"
                    >
                      Delete
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}
        <div className="border-t border-hairline px-6 pt-3 pb-4 text-label text-pretty text-ink-muted">
          Each message names the issue and the agent and links back here. No call content goes to
          Slack.
        </div>
      </div>
      {failure && (
        <span role="alert" className="text-label text-critical">
          {failure}
        </span>
      )}
    </div>
  );
};
