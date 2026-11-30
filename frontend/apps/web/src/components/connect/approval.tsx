'use client';

import { useState, useTransition } from 'react';

import { History, Layers } from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';

import {
  allowConnectionAction,
  cancelConnectionAction,
  switchAccountForConnectionAction,
} from '@/actions/assistant-connection';
import { ConnectCard } from '@/components/connect/connect-card';
import { useAnswer } from '@/components/connect/use-answer';

import type { ConnectionRequest } from '@/client/types.gen';
import type { FC } from 'react';

interface Props {
  request: ConnectionRequest;
  assistant: string;
  person: { name: string; email: string };
}

const initials = ({ name, email }: Props['person']): string =>
  (name
    ? name
        .split(/\s+/)
        .map((word) => word[0])
        .slice(0, 2)
        .join('')
    : (email[0] ?? '?')
  ).toUpperCase();

/** The signed-in person allows or cancels the assistant (frames 1a to 1j). */
export const Approval: FC<Props> = ({ request, assistant, person }) => {
  const { busy, failed, send } = useAnswer();
  const [switching, startSwitch] = useTransition();
  const [answer, setAnswer] = useState<'allow' | 'cancel'>('allow');

  return (
    <ConnectCard title={`${assistant} wants to connect to Connexity`}>
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-[16px_minmax(0,1fr)] items-start gap-3">
          <Layers className="mt-[3px] size-4 text-ink-secondary" aria-hidden />
          <span className="text-pretty">
            It will see and work in the workspaces you can reach, on your behalf.
          </span>
        </div>
        <div className="grid grid-cols-[16px_minmax(0,1fr)] items-start gap-3">
          <History className="mt-[3px] size-4 text-ink-secondary" aria-hidden />
          <span className="text-pretty">
            Everything it does is recorded as done by your assistant.
          </span>
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-3 rounded-md border border-hairline bg-surface-0 p-3">
          <span
            aria-hidden
            className="flex size-9 flex-none items-center justify-center rounded-full border border-hairline bg-wash text-label font-medium text-ink"
          >
            {initials(person)}
          </span>
          <span className="flex min-w-0 flex-col">
            <span className="font-medium wrap-anywhere">{person.name || person.email}</span>
            {person.name && (
              <span className="text-label wrap-anywhere text-ink-secondary">{person.email}</span>
            )}
          </span>
        </div>
        <span className="text-label text-ink-secondary">
          Not you?{' '}
          <button
            type="button"
            disabled={busy || switching}
            onClick={() => startSwitch(() => switchAccountForConnectionAction(request))}
            className="cursor-pointer border-0 bg-transparent p-0 text-label text-ink underline"
          >
            Switch account
          </button>
        </span>
      </div>

      <div className="flex flex-col gap-2">
        {failed && (
          <span role="alert" className="text-label text-critical">
            That did not go through. Try again.
          </span>
        )}
        <div className="flex gap-2">
          <Button
            variant="secondary"
            className="h-10 flex-1"
            disabled={busy || switching}
            onClick={() => {
              setAnswer('cancel');
              void send(() => cancelConnectionAction(request));
            }}
          >
            Cancel
          </Button>
          <Button
            className="h-10 flex-1"
            disabled={busy || switching}
            aria-busy={busy && answer === 'allow'}
            onClick={() => {
              setAnswer('allow');
              void send(() => allowConnectionAction(request));
            }}
          >
            {busy && answer === 'allow' ? 'Allowing…' : 'Allow'}
          </Button>
        </div>
      </div>
    </ConnectCard>
  );
};

export default Approval;
