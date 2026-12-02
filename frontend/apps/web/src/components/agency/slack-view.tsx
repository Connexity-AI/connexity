'use client';

import { useState, useTransition } from 'react';
import { useRouter } from 'next/navigation';

import {
  Check,
  ChevronDown,
  ChevronRight,
  Ellipsis,
  OctagonAlert,
  TriangleAlert,
} from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@workspace/ui/components/ui/dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@workspace/ui/components/ui/dropdown-menu';
import { cn } from '@workspace/ui/lib/utils';

import {
  allowSlackWorkspaceAction,
  disconnectSlackAction,
  readSlackChannelsAction,
  sendSlackTestAction,
  startSlackConnectAction,
} from '@/actions/slack';

import type { SlackChannels, SlackConnectionPublic, SlackSection } from '@/client/types.gen';
import type { FC } from 'react';

const MENU_ITEM = 'flex h-[34px] items-center rounded-sm px-2.5 text-label';

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const day = (iso: string) =>
  new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

export type SlackNotice = 'connected' | 'cancelled' | 'failed' | null;

interface Props {
  agencyId: string;
  section: SlackSection;
  notice: SlackNotice;
  /** The connection Slack just sent the Admin back with: its workspaces open. */
  justConnected: string | null;
}

/**
 * Agency settings › Slack (designs/screens/Connexity Agency.dc.html, prompt
 * designs/32-slack-connection.md): connect one or more Slack workspaces, choose which
 * workspaces may use each, send a test, reconnect and disconnect. Admins only.
 */
export const SlackView: FC<Props> = ({ agencyId, section, notice, justConnected }) => {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [connections, setConnections] = useState(section.connections);
  const [open, setOpen] = useState<string | null>(justConnected);
  const [failure, setFailure] = useState<string | null>(null);
  const [testing, setTesting] = useState<Testing | null>(null);
  const [disconnecting, setDisconnecting] = useState<SlackConnectionPublic | null>(null);

  const connect = (connectionId?: string) => {
    setFailure(null);
    startTransition(async () => {
      const result = await startSlackConnectAction(agencyId, connectionId);
      if (!result.ok) return setFailure(result.message);
      window.location.assign(result.url);
    });
  };

  const allow = (connection: SlackConnectionPublic, workspaceId: string, allowed: boolean) => {
    setFailure(null);
    startTransition(async () => {
      const result = await allowSlackWorkspaceAction(agencyId, connection.id, workspaceId, allowed);
      if (!result.ok) return setFailure(result.message);
      setConnections((all) => all.map((c) => (c.id === connection.id ? result.connection : c)));
    });
  };

  const openTest = (connection: SlackConnectionPublic) => {
    setTesting({ connection, channels: null, error: null });
    startTransition(async () => {
      const answer = await readSlackChannelsAction(agencyId, connection.id);
      setTesting((t) =>
        t?.connection.id !== connection.id
          ? t
          : answer.ok
            ? { ...t, channels: answer.channels }
            : { ...t, error: answer.message }
      );
    });
  };

  const disconnect = () => {
    if (!disconnecting) return;
    const { id } = disconnecting;
    setDisconnecting(null);
    setFailure(null);
    startTransition(async () => {
      const result = await disconnectSlackAction(agencyId, id);
      if (!result.ok) return setFailure(result.message);
      setConnections((all) => all.filter((c) => c.id !== id));
      router.refresh();
    });
  };

  const tryAgain = (
    <button
      type="button"
      disabled={isPending}
      onClick={() => connect()}
      className="cursor-pointer border-0 bg-transparent p-0 font-medium text-ink underline"
    >
      Try again
    </button>
  );

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {notice === 'cancelled' && (
        <span role="status" className="flex flex-wrap gap-1.5 text-label text-ink-secondary">
          <span>Connecting Slack was cancelled.</span>
          {tryAgain}
        </span>
      )}
      {notice === 'failed' && (
        <span role="alert" className="flex items-start gap-1.5 text-label text-critical">
          <OctagonAlert className="mt-0.5 size-3.5 flex-none" aria-hidden />
          <span>Slack didn’t finish connecting. {tryAgain}</span>
        </span>
      )}

      {connections.length === 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-hairline bg-surface-1 px-6 py-5">
          <span className="text-ink">Send alerts to your team&apos;s Slack channels.</span>
          <Button type="button" disabled={isPending} onClick={() => connect()}>
            Connect Slack
          </Button>
        </div>
      ) : (
        <div className="rounded-xl border border-hairline bg-surface-1">
          {connections.map((connection, i) => (
            <ConnectionRow
              key={connection.id}
              connection={connection}
              first={i === 0}
              open={open === connection.id && connection.state === 'connected'}
              fresh={connection.id === justConnected}
              isPending={isPending}
              onToggle={() => setOpen((o) => (o === connection.id ? null : connection.id))}
              onAllow={(workspaceId, allowed) => allow(connection, workspaceId, allowed)}
              onTest={() => openTest(connection)}
              onReconnect={() => connect(connection.id)}
              onDisconnect={() => setDisconnecting(connection)}
            />
          ))}
          <div className="border-t border-hairline px-6 py-3">
            <Button
              type="button"
              variant="secondary"
              disabled={isPending}
              onClick={() => connect()}
              className="px-3.5"
            >
              Connect another Slack
            </Button>
          </div>
          <div className="border-t border-hairline px-6 pt-3 pb-4 text-label text-pretty text-ink-muted">
            Only Admins see this. No call content goes to Slack.
          </div>
        </div>
      )}

      {failure && (
        <span role="alert" className="text-label text-critical">
          {failure}
        </span>
      )}

      {testing && (
        <TestDialog
          key={testing.connection.id}
          agencyId={agencyId}
          testing={testing}
          onClose={() => setTesting(null)}
        />
      )}

      <Dialog
        open={disconnecting !== null}
        onOpenChange={(isOpen) => !isOpen && setDisconnecting(null)}
      >
        <DialogContent>
          <DialogTitle>Disconnect {disconnecting?.name}?</DialogTitle>
          <DialogDescription className="text-body text-ink-secondary">
            Connexity stops sending to it. Messages already in Slack stay.
          </DialogDescription>
          <div className="flex justify-end gap-2">
            <DialogClose asChild>
              <Button type="button" variant="secondary" className="px-3.5">
                Cancel
              </Button>
            </DialogClose>
            <Button
              type="button"
              onClick={disconnect}
              className="bg-critical text-surface-0 hover:opacity-90"
            >
              Disconnect
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

interface RowProps {
  connection: SlackConnectionPublic;
  first: boolean;
  open: boolean;
  fresh: boolean;
  isPending: boolean;
  onToggle: () => void;
  onAllow: (workspaceId: string, allowed: boolean) => void;
  onTest: () => void;
  onReconnect: () => void;
  onDisconnect: () => void;
}

const ConnectionRow: FC<RowProps> = ({
  connection,
  first,
  open,
  fresh,
  isPending,
  onToggle,
  onAllow,
  onTest,
  onReconnect,
  onDisconnect,
}) => {
  const broken = connection.state === 'needs_reconnecting';
  const used = connection.workspaces.filter((w) => w.allowed).length;
  const by = connection.connected_by ? `Connected by ${connection.connected_by}` : 'Connected';

  return (
    <div className={cn(!first && 'border-t border-hairline', broken && 'bg-warning-bg')}>
      <div className="flex flex-wrap items-center justify-between gap-3 py-3 pr-4 pl-6 md:min-h-14">
        <span className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate font-medium text-ink">{connection.name}</span>
          {broken ? (
            <span className="flex items-start gap-1.5 text-label text-warning">
              <TriangleAlert className="mt-0.5 size-3.5 flex-none" aria-hidden />
              <span>
                {connection.state_reason ?? 'Slack access was removed. Alerts can’t be delivered.'}
              </span>
            </span>
          ) : (
            <span suppressHydrationWarning className="text-label text-ink-secondary">
              {by} on {day(connection.connected_at)}
            </span>
          )}
        </span>
        <span className="flex flex-none items-center gap-2">
          {broken ? (
            <Button
              type="button"
              variant="secondary"
              disabled={isPending}
              onClick={onReconnect}
              className="px-3.5"
            >
              Reconnect
            </Button>
          ) : (
            <button
              type="button"
              onClick={onToggle}
              aria-expanded={open}
              className="flex h-8 cursor-pointer items-center gap-1 rounded-md border-0 bg-transparent px-2 text-label text-ink-secondary hover:bg-wash hover:text-ink"
            >
              <span>
                {used === 0
                  ? 'No workspace uses this Slack yet.'
                  : `Used by ${plural(used, 'workspace', 'workspaces')}`}
              </span>
              {open ? (
                <ChevronDown className="size-3.5" aria-hidden />
              ) : (
                <ChevronRight className="size-3.5" aria-hidden />
              )}
            </button>
          )}
          <DropdownMenu>
            <DropdownMenuTrigger
              aria-label={`More for ${connection.name}`}
              className="flex size-8 cursor-pointer items-center justify-center rounded-md border-0 bg-transparent p-0 text-ink-muted outline-none hover:bg-wash hover:text-ink"
            >
              <Ellipsis className="size-4" aria-hidden />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="end"
              sideOffset={4}
              className="z-20 flex w-[200px] flex-col overflow-visible rounded-md border-hairline bg-surface-2 p-1 text-ink shadow-menu"
            >
              <DropdownMenuItem
                disabled={broken}
                onSelect={onTest}
                className={cn(MENU_ITEM, 'cursor-pointer focus:bg-wash')}
              >
                Send a test
              </DropdownMenuItem>
              <DropdownMenuItem
                disabled={isPending}
                onSelect={onReconnect}
                className={cn(MENU_ITEM, 'cursor-pointer focus:bg-wash')}
              >
                Reconnect
              </DropdownMenuItem>
              <DropdownMenuItem
                onSelect={onDisconnect}
                className={cn(MENU_ITEM, 'cursor-pointer text-critical focus:bg-wash')}
              >
                Disconnect
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </span>
      </div>

      {open && (
        <div className="flex flex-col gap-1 border-t border-hairline px-6 py-3">
          {fresh && used === 0 && (
            <div className="pb-1 text-label text-ink-secondary">
              Choose which workspaces may send alerts to this Slack.
            </div>
          )}
          {connection.workspaces.map((workspace) => (
            <div key={workspace.id} className="flex min-h-9 items-center justify-between gap-4">
              <span className="truncate text-ink">{workspace.name}</span>
              <button
                type="button"
                role="switch"
                aria-checked={workspace.allowed}
                aria-label={`${workspace.name} may send alerts to ${connection.name}`}
                disabled={isPending}
                onClick={() => onAllow(workspace.id, !workspace.allowed)}
                className={cn(
                  'relative h-5 w-9 flex-none cursor-pointer rounded-full border p-0 transition-colors',
                  workspace.allowed
                    ? 'border-accent-ink bg-accent-ink'
                    : 'border-border-control bg-unchecked-bg'
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    'absolute top-0.5 block size-3.5 rounded-full transition-all',
                    workspace.allowed ? 'left-[18px] bg-on-accent' : 'left-0.5 bg-ink-secondary'
                  )}
                />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

interface Testing {
  connection: SlackConnectionPublic;
  /** Null while they load. */
  channels: SlackChannels | null;
  error: string | null;
}

interface TestDialogProps {
  agencyId: string;
  testing: Testing;
  onClose: () => void;
}

type TestResult = { sent: true; channel: string } | { sent: false; message: string } | null;

const TestDialog: FC<TestDialogProps> = ({ agencyId, testing, onClose }) => {
  const { connection, channels, error: loadError } = testing;
  const [isPending, startTransition] = useTransition();
  const [picked, setPicked] = useState<string | null>(null);
  const [result, setResult] = useState<TestResult>(null);
  const chosen = picked ?? channels?.channels[0]?.id ?? null;

  const channel = channels?.channels.find((c) => c.id === chosen) ?? null;

  const send = () => {
    if (!channel) return;
    setResult(null);
    startTransition(async () => {
      const answer = await sendSlackTestAction(agencyId, connection.id, channel.id);
      setResult(
        answer.ok ? { sent: true, channel: channel.name } : { sent: false, message: answer.message }
      );
    });
  };

  return (
    <Dialog open onOpenChange={(isOpen) => !isOpen && onClose()}>
      <DialogContent>
        <DialogTitle>Send a test</DialogTitle>
        <DialogDescription className="text-body text-ink-secondary">
          A short message from Connexity to a channel in {connection.name}.
        </DialogDescription>

        <div className="flex flex-col gap-1.5">
          <span className="text-label text-ink-secondary">Channel</span>
          {loadError ? (
            <span role="alert" className="text-label text-critical">
              {loadError}
            </span>
          ) : !channels ? (
            <span className="text-label text-ink-secondary">Loading channels…</span>
          ) : channels.channels.length === 0 ? (
            <span className="text-label text-ink-secondary">No channels yet.</span>
          ) : (
            <DropdownMenu>
              <DropdownMenuTrigger className="flex h-9 cursor-pointer items-center justify-between rounded-md border border-border-control bg-surface-0 px-2.5 text-body text-ink outline-none">
                <span>#{channel?.name}</span>
                <ChevronDown className="size-3.5 text-ink-secondary" aria-hidden />
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="start"
                sideOffset={4}
                className="z-50 flex max-h-72 w-(--radix-dropdown-menu-trigger-width) flex-col overflow-y-auto rounded-md border-hairline bg-surface-2 p-1 text-ink shadow-menu"
              >
                {channels.channels.map((c) => (
                  <DropdownMenuItem
                    key={c.id}
                    onSelect={() => {
                      setPicked(c.id);
                      setResult(null);
                    }}
                    className={cn(MENU_ITEM, 'cursor-pointer justify-between gap-2 focus:bg-wash')}
                  >
                    <span className="flex min-w-0 items-baseline gap-2">
                      <span className="truncate">#{c.name}</span>
                      {c.private && <span className="text-ink-muted">Private</span>}
                    </span>
                    {c.id === chosen && <Check className="size-3.5 flex-none" aria-hidden />}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          {channels && (
            <span className="text-label text-pretty text-ink-muted">
              {channels.note}
              {channels.more && ' Only the first channels by name are listed.'}
            </span>
          )}
        </div>

        {result?.sent && (
          <span role="status" className="flex items-center gap-1.5 text-label text-ink">
            <Check className="size-3.5 flex-none" aria-hidden />
            <span>Sent to #{result.channel}</span>
          </span>
        )}
        {result && !result.sent && (
          <span role="alert" className="flex items-start gap-1.5 text-label text-critical">
            <OctagonAlert className="mt-0.5 size-3.5 flex-none" aria-hidden />
            <span>{result.message}</span>
          </span>
        )}

        <div className="flex justify-end gap-2">
          <DialogClose asChild>
            <Button type="button" variant="secondary" className="px-3.5">
              {result?.sent ? 'Close' : 'Cancel'}
            </Button>
          </DialogClose>
          <Button type="button" disabled={!channel || isPending} onClick={send}>
            Send
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default SlackView;
