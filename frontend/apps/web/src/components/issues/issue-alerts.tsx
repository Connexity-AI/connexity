'use client';

import { useEffect, useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { BellOff, ChevronDown } from 'lucide-react';

import { cn } from '@workspace/ui/lib/utils';

import { muteIssueAction } from '@/actions/alerts';
import { lastSent, monthDayOf, untilDay } from '@/components/settings/alert-format';
import { useWorkspaceId } from '@/hooks/use-workspace-id';

import type { IssuePagePublic } from '@/client/types.gen';
import type { FC } from 'react';

const BUTTON =
  'flex h-9 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg border border-border-control bg-transparent px-3 text-body text-ink no-underline hover:bg-wash';
const POPOVER =
  'absolute top-[42px] right-0 z-20 flex flex-col gap-3 rounded-xl border border-hairline bg-surface-2 p-4 shadow-menu';

/** Closes a popover on a click outside it (the design's [data-pop]). */
const useOutside = (open: boolean, close: () => void) => {
  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (!(event.target as Element).closest('[data-pop]')) close();
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open, close]);
};

const mutedText = (issue: IssuePagePublic) =>
  issue.muted_until ? `Muted until ${monthDayOf(issue.muted_until)}` : 'Muted';

/**
 * "Alert me about this issue", or "Covered by N alerts" with its popover
 * (designs/screens/Connexity Issue.dc.html, B8).
 */
export const IssueAlertButton: FC<{ issue: IssuePagePublic }> = ({ issue }) => {
  const ws = useWorkspaceId();
  const [open, setOpen] = useState(false);
  useOutside(open, () => setOpen(false));
  const covering = issue.covered_by ?? [];

  if (covering.length === 0) {
    return (
      <Link href={UrlGenerator.newAlert(ws, issue.id)} className={BUTTON}>
        Alert me about this issue
      </Link>
    );
  }
  return (
    <div data-pop="1" className="relative">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={BUTTON}
      >
        Covered by {covering.length} alert{covering.length === 1 ? '' : 's'}
        <ChevronDown className="size-3.5 text-ink-secondary" aria-hidden />
      </button>
      {open && (
        <div className={cn(POPOVER, 'w-[400px]')}>
          <span className="text-label text-ink-secondary">Alerts that cover this issue</span>
          <div className="-mx-2 flex flex-col">
            {covering.map((alert) => (
              <Link
                key={alert.id}
                href={UrlGenerator.alert(ws, alert.id)}
                className="flex flex-col gap-0.5 rounded-lg p-2 text-ink no-underline hover:bg-wash"
              >
                <span className="text-pretty">{alert.sentence}</span>
                <span suppressHydrationWarning className="text-label text-ink-muted">
                  {alert.last_sent_at
                    ? `Last sent ${lastSent(alert.last_sent_at)}`
                    : 'Nothing sent yet'}
                </span>
              </Link>
            ))}
          </div>
          {issue.muted && (
            <span suppressHydrationWarning className="text-label text-ink-secondary">
              Muted, so neither sends: {mutedText(issue).toLowerCase()}.
            </span>
          )}
          <Link
            href={UrlGenerator.newAlert(ws, issue.id)}
            className="self-start text-label text-ink-secondary"
          >
            New alert for this issue
          </Link>
        </div>
      )}
    </div>
  );
};

type Duration = 'day' | 'week' | 'until_unmuted';

/** Mute with its popover, or the muted pill with Unmute (B9 and B10). */
export const MuteButton: FC<{ issue: IssuePagePublic }> = ({ issue }) => {
  const ws = useWorkspaceId();
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [open, setOpen] = useState(false);
  const [duration, setDuration] = useState<Duration>('week');
  const [failure, setFailure] = useState<string | null>(null);
  useOutside(open, () => setOpen(false));

  const set = (value: Duration | 'unmute') => {
    setFailure(null);
    startTransition(async () => {
      const result = await muteIssueAction(ws, issue.id, value);
      if (!result.ok) return setFailure(result.message);
      setOpen(false);
      router.refresh();
    });
  };

  if (issue.muted) {
    return (
      <span className="flex h-9 items-center gap-1 rounded-lg border border-hairline pr-1 pl-3 text-label whitespace-nowrap text-ink-secondary">
        <BellOff className="size-3.5" aria-hidden />
        <span suppressHydrationWarning>{mutedText(issue)}</span>
        <button
          type="button"
          disabled={isPending}
          onClick={() => set('unmute')}
          className="ml-1 h-7 cursor-pointer rounded-md border-0 bg-transparent px-2 text-label font-medium text-ink hover:bg-wash"
        >
          Unmute
        </button>
      </span>
    );
  }

  const options: [Duration, string, string | null][] = [
    ['day', 'For a day', `Until ${untilDay(1)}`],
    ['week', 'For a week', `Until ${untilDay(7)}`],
    ['until_unmuted', 'Until unmuted', null],
  ];
  return (
    <div data-pop="1" className="relative">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={BUTTON}
      >
        Mute
      </button>
      {open && (
        <div className={cn(POPOVER, 'w-80')}>
          <div className="flex flex-col gap-1">
            <span className="font-medium">Mute this issue</span>
            <span className="text-label text-pretty text-ink-secondary">
              No alert sends about it while it is muted.
            </span>
          </div>
          <div className="flex flex-col gap-1">
            {options.map(([value, label, sub]) => {
              const on = duration === value;
              return (
                <div
                  key={value}
                  role="radio"
                  aria-checked={on}
                  onClick={() => setDuration(value)}
                  className={cn(
                    'flex cursor-pointer items-start gap-2.5 rounded-lg border px-2.5 py-2',
                    on ? 'border-border-control bg-wash' : 'border-transparent'
                  )}
                >
                  <span
                    className={cn(
                      'mt-[3px] size-4 flex-none rounded-full',
                      on ? 'border-[5px] border-ink' : 'border-[1.5px] border-border-control'
                    )}
                  />
                  <span className="flex flex-col">
                    <span>{label}</span>
                    {sub && (
                      <span suppressHydrationWarning className="text-label text-ink-muted">
                        {sub}
                      </span>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
          <span className="text-label text-ink-muted">It still counts in the score.</span>
          {failure && (
            <span role="alert" className="text-label text-critical">
              {failure}
            </span>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="h-9 cursor-pointer rounded-lg border-0 bg-transparent px-3 text-body text-ink-secondary hover:bg-wash hover:text-ink"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={isPending}
              onClick={() => set(duration)}
              className="h-9 cursor-pointer rounded-lg border-0 bg-accent-ink px-3.5 text-body font-medium text-on-accent hover:opacity-90"
            >
              Mute
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
