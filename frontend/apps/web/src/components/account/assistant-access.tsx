'use client';

import { useState, useTransition } from 'react';

import { Button } from '@workspace/ui/components/ui/button';
import { cn } from '@workspace/ui/lib/utils';

import { revokePersonalAccessTokenAction } from '@/actions/personal-access-tokens';
import { CreateTokenDialog } from '@/components/account/create-token-dialog';
import { isErrorApiResult } from '@/utils/api';

import type { PersonalAccessTokenPublic } from '@/client/types.gen';
import type { FC } from 'react';

interface Props {
  tokens: PersonalAccessTokenPublic[];
  /** The deployment has an MCP address to connect to. */
  canCreate: boolean;
  /** A name none of these tokens has. */
  suggestedName: string;
}

/**
 * Account › Assistant access (designs/screens/Connexity Account.dc.html, section 3).
 * Lists the person's personal access tokens; OAuth connections come with the Account
 * feature.
 */
export const AssistantAccess: FC<Props> = ({ tokens, canCreate, suggestedName }) => {
  const [revoked, setRevoked] = useState<Set<string>>(new Set());
  const [failed, setFailed] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();
  const [dialogOpen, setDialogOpen] = useState(false);

  const revoke = (token: PersonalAccessTokenPublic) => {
    setFailed(null);
    startTransition(async () => {
      const result = await revokePersonalAccessTokenAction(token.id);
      if (isErrorApiResult(result)) {
        setFailed(token.id);
        return;
      }
      setRevoked((current) => new Set(current).add(token.id));
    });
  };

  return (
    <div className="overflow-hidden rounded-xl border border-hairline bg-surface-1">
      <div className="flex items-start justify-between gap-6 py-4 pr-4 pl-6">
        <span className="text-pretty text-ink-secondary">
          Anything your assistant does is recorded as done by your assistant on your behalf. An
          assistant reaches exactly the workspaces you can access.
        </span>
        {canCreate && (
          <Button
            variant="secondary"
            className="h-8 flex-none text-label"
            onClick={() => setDialogOpen(true)}
          >
            Create token
          </Button>
        )}
      </div>
      {!canCreate && (
        <div className="border-t border-hairline px-6 py-3.5 text-pretty">
          The MCP address is not configured on this deployment, so there is no way to connect an
          assistant yet.
        </div>
      )}
      {tokens.length === 0 && (
        <div className="flex min-h-[52px] items-center border-t border-hairline px-6 py-3.5 text-pretty text-ink-secondary">
          {canCreate
            ? 'No tokens yet. Create one to connect Claude Code with a setup prompt.'
            : 'No tokens yet.'}
        </div>
      )}
      {tokens.map((token) => {
        const gone = revoked.has(token.id);
        return (
          <div
            key={token.id}
            className="flex min-h-[52px] items-center justify-between gap-3 border-t border-hairline pr-4 pl-6"
          >
            <span className="flex flex-col">
              <span className={cn('wrap-anywhere', gone ? 'text-ink-muted' : 'text-ink')}>
                {token.name}
              </span>
              {failed === token.id && !gone && (
                <span role="alert" className="text-label text-critical">
                  Could not revoke. Try again.
                </span>
              )}
            </span>
            {gone ? (
              <span className="text-label text-ink-muted">Revoked</span>
            ) : (
              <button
                type="button"
                disabled={isPending}
                onClick={() => revoke(token)}
                className="h-7 cursor-pointer rounded-sm px-2.5 text-label text-ink-secondary hover:bg-wash hover:text-ink disabled:cursor-default"
              >
                Revoke
              </button>
            )}
          </div>
        );
      })}
      <CreateTokenDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        suggestedName={suggestedName}
      />
    </div>
  );
};

export default AssistantAccess;
