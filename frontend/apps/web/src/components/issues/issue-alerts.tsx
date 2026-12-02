'use client';

import { useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { BellOff, BellPlus, ChevronDown } from 'lucide-react';

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@workspace/ui/components/ui/dropdown-menu';
import { cn } from '@workspace/ui/lib/utils';

import { muteIssueAction } from '@/actions/alerts';
import { useWorkspaceId } from '@/hooks/use-workspace-id';

import type { IssuePagePublic } from '@/client/types.gen';
import type { FC } from 'react';

const BUTTON =
  'flex h-9 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg border border-border-control bg-transparent px-3 text-body text-ink no-underline outline-none hover:bg-wash';
const MENU = 'z-20 flex flex-col rounded-md border-hairline bg-surface-2 p-1 text-ink shadow-menu';
const ITEM =
  'flex cursor-pointer flex-col items-start gap-0.5 rounded-sm px-2.5 py-2 text-label focus:bg-wash';

const until = (iso: string) =>
  new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

/** "Alert me about this issue", or the alerts that already take it. */
export const IssueAlertButton: FC<{ issue: IssuePagePublic }> = ({ issue }) => {
  const ws = useWorkspaceId();
  const covering = issue.covered_by ?? [];
  if (covering.length === 0) {
    return (
      <Link href={UrlGenerator.newAlert(ws, issue.id)} className={BUTTON}>
        <BellPlus className="size-4" aria-hidden />
        Alert me about this issue
      </Link>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={BUTTON}>
        Covered by {covering.length} alert{covering.length === 1 ? '' : 's'}
        <ChevronDown className="size-3.5" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={4} className={cn(MENU, 'w-[360px]')}>
        {covering.map((alert) => (
          <DropdownMenuItem key={alert.id} asChild className={ITEM}>
            <Link
              href={UrlGenerator.alert(ws, alert.id)}
              className="text-pretty text-ink no-underline"
            >
              {alert.sentence}
            </Link>
          </DropdownMenuItem>
        ))}
        <DropdownMenuItem asChild className={ITEM}>
          <Link
            href={UrlGenerator.newAlert(ws, issue.id)}
            className="text-ink-secondary no-underline"
          >
            Alert me about this issue
          </Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
};

/** Mute for a day, a week or until unmuted; muted, the line with Unmute. */
export const MuteButton: FC<{ issue: IssuePagePublic }> = ({ issue }) => {
  const ws = useWorkspaceId();
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [failure, setFailure] = useState<string | null>(null);

  const set = (duration: 'day' | 'week' | 'until_unmuted' | 'unmute') => {
    setFailure(null);
    startTransition(async () => {
      const result = await muteIssueAction(ws, issue.id, duration);
      if (!result.ok) return setFailure(result.message);
      router.refresh();
    });
  };

  if (issue.muted) {
    return (
      <span className="flex items-center gap-2 text-label text-ink-secondary">
        <BellOff className="size-4" aria-hidden />
        <span suppressHydrationWarning>
          {issue.muted_until ? `Muted until ${until(issue.muted_until)}` : 'Muted until unmuted'}
        </span>
        <button
          type="button"
          disabled={isPending}
          onClick={() => set('unmute')}
          className="cursor-pointer border-0 bg-transparent p-0 text-label text-ink underline"
        >
          Unmute
        </button>
      </span>
    );
  }
  return (
    <span className="flex items-center gap-2">
      <DropdownMenu>
        <DropdownMenuTrigger disabled={isPending} className={BUTTON}>
          <BellOff className="size-4" aria-hidden />
          Mute
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" sideOffset={4} className={cn(MENU, 'w-[240px]')}>
          {(
            [
              ['day', 'For a day'],
              ['week', 'For a week'],
              ['until_unmuted', 'Until unmuted'],
            ] as const
          ).map(([value, label]) => (
            <DropdownMenuItem key={value} onSelect={() => set(value)} className={ITEM}>
              {label}
            </DropdownMenuItem>
          ))}
          <span className="px-2.5 pt-1 pb-2 text-label text-ink-muted">
            No alert sends about it. It still counts in the score.
          </span>
        </DropdownMenuContent>
      </DropdownMenu>
      {failure && (
        <span role="alert" className="text-label text-critical">
          {failure}
        </span>
      )}
    </span>
  );
};
