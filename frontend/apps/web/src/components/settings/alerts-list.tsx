'use client';

import { useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { Ellipsis, Plus, TriangleAlert } from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@workspace/ui/components/ui/dropdown-menu';
import { cn } from '@workspace/ui/lib/utils';

import { deleteAlertAction, setAlertOnAction } from '@/actions/alerts';

import type { AlertsPagePublic } from '@/client/types.gen';
import type { FC } from 'react';

const MENU_ITEM = 'flex h-[34px] items-center rounded-sm px-2.5 text-label';
const ASK = 'Set up Connexity alerts for critical issues.';

/** "2 hours ago", "Nov 21". */
export const since = (iso: string) => {
  const at = new Date(iso);
  const minutes = Math.round((Date.now() - at.getTime()) / 60_000);
  if (minutes < 60) return minutes <= 1 ? 'just now' : `${minutes} minutes ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`;
  return at.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
};

interface Props {
  workspace: string;
  page: AlertsPagePublic;
}

/** Settings › Alerts: one sentence per alert (designs/screens/Connexity Alerts.dc.html). */
export const AlertsList: FC<Props> = ({ workspace, page }) => {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [failure, setFailure] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const { alerts, slack } = page;

  const act = (run: () => Promise<{ ok: true } | { ok: false; message: string }>) => {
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
    setTimeout(() => setCopied(false), 1500);
  };

  const noSlack = !slack.connected && (
    <div className="flex flex-col gap-2 rounded-xl border border-hairline bg-surface-1 px-6 py-5">
      <span className="font-medium text-ink">Slack messages about issues</span>
      <span className="text-pretty text-ink-secondary">
        Alerts send to Slack, and no Slack is connected for this workspace yet.
      </span>
      {slack.is_admin ? (
        <Link href={UrlGenerator.agency('slack')} className="self-start text-ink underline">
          Connect Slack in agency settings
        </Link>
      ) : (
        <span className="text-ink-secondary">Ask an agency admin to connect Slack.</span>
      )}
    </div>
  );

  // Without Slack there is nothing to write to; existing alerts still show, with why
  // they cannot deliver.
  if (!slack.connected && alerts.length === 0) return noSlack;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {noSlack}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-pretty text-ink-secondary">
          An alert sends a Slack message when an issue is new, reopened or spiking. You choose which
          issues and which channels.
        </span>
        <Button asChild>
          <Link href={UrlGenerator.newAlert(workspace)} className="no-underline">
            <Plus className="size-4" aria-hidden />
            New alert
          </Link>
        </Button>
      </div>

      {alerts.length === 0 ? (
        <div className="flex flex-col gap-2 rounded-xl border border-hairline bg-surface-1 px-6 py-5">
          <span className="text-ink">No alerts yet.</span>
          <span className="text-label text-ink-secondary">
            Or ask your assistant:{' '}
            <button
              type="button"
              onClick={copy}
              className="cursor-pointer border-0 bg-transparent p-0 text-ink underline"
            >
              “{ASK}”
            </button>{' '}
            {copied && <span role="status">Copied</span>}
          </span>
        </div>
      ) : (
        <div className="rounded-xl border border-hairline bg-surface-1">
          {alerts.map((alert, i) => (
            <div
              key={alert.id}
              className={cn(
                'flex items-start justify-between gap-3 py-3 pr-4 pl-6',
                i > 0 && 'border-t border-hairline',
                alert.cannot_deliver && 'bg-warning-bg'
              )}
            >
              <Link
                href={UrlGenerator.alert(workspace, alert.id)}
                className={cn(
                  'flex min-w-0 flex-col gap-0.5 no-underline',
                  alert.state === 'off' && 'opacity-60'
                )}
              >
                <span className="text-pretty text-ink">{alert.sentence}</span>
                {alert.cannot_deliver ? (
                  <span className="flex items-start gap-1.5 text-label text-warning">
                    <TriangleAlert className="mt-0.5 size-3.5 flex-none" aria-hidden />
                    {alert.cannot_deliver}
                  </span>
                ) : (
                  <span suppressHydrationWarning className="text-label text-ink-secondary">
                    {alert.state === 'off'
                      ? 'Off'
                      : alert.state === 'silent'
                        ? 'Silent while the issue is archived'
                        : alert.last_sent_at
                          ? `Last sent ${since(alert.last_sent_at)} · ${alert.sent_30d} in the last 30 days`
                          : 'Nothing sent yet'}
                  </span>
                )}
              </Link>
              <DropdownMenu>
                <DropdownMenuTrigger
                  aria-label="More for this alert"
                  className="flex size-8 flex-none cursor-pointer items-center justify-center rounded-md border-0 bg-transparent p-0 text-ink-muted outline-none hover:bg-wash hover:text-ink"
                >
                  <Ellipsis className="size-4" aria-hidden />
                </DropdownMenuTrigger>
                <DropdownMenuContent
                  align="end"
                  sideOffset={4}
                  className="z-20 flex w-[180px] flex-col rounded-md border-hairline bg-surface-2 p-1 text-ink shadow-menu"
                >
                  <DropdownMenuItem
                    disabled={isPending}
                    onSelect={() =>
                      act(() => setAlertOnAction(workspace, alert.id, !alert.enabled))
                    }
                    className={cn(MENU_ITEM, 'cursor-pointer focus:bg-wash')}
                  >
                    {alert.enabled ? 'Turn off' : 'Turn on'}
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    disabled={isPending}
                    onSelect={() => act(() => deleteAlertAction(workspace, alert.id))}
                    className={cn(MENU_ITEM, 'cursor-pointer text-critical focus:bg-wash')}
                  >
                    Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          ))}
          <div className="border-t border-hairline px-6 pt-3 pb-4 text-label text-pretty text-ink-muted">
            Each message names the issue and the agent and links back here. No call content goes to
            Slack.
          </div>
        </div>
      )}
      {failure && (
        <span role="alert" className="text-label text-critical">
          {failure}
        </span>
      )}
    </div>
  );
};
