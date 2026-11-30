'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';

import { Button } from '@workspace/ui/components/ui/button';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogTitle,
} from '@workspace/ui/components/ui/dialog';

import { copyFetched } from '@/lib/copy-fetched';
import { createNamedTokenAction } from '@/actions/personal-access-tokens';
import { Field } from '@/components/auth/field';

import type { FC, FormEvent } from 'react';

const NAME_MAX_LENGTH = 60;

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** A name none of the person's tokens has. */
  suggestedName: string;
}

/**
 * Create token (designs/screens/Connexity Account.dc.html): asks for a name, then hands
 * over the setup prompt. The prompt stays here until the dialog closes, to be copied
 * again; the token itself is never shown.
 */
export const CreateTokenDialog: FC<Props> = ({ open, onOpenChange, suggestedName }) => {
  const router = useRouter();
  const [typed, setTyped] = useState<string | null>(null);
  const [problem, setProblem] = useState<'taken' | 'failed' | null>(null);
  const [creating, setCreating] = useState(false);
  const [prompt, setPrompt] = useState<string | null>(null);
  const [copied, setCopied] = useState(true);

  const name = typed ?? suggestedName;
  const tooLong = name.trim().length > NAME_MAX_LENGTH;
  const canCreate = name.trim().length > 0 && !tooLong && !creating;

  const change = (next: boolean) => {
    // Closing while the token is being made would lose the only copy of its prompt.
    if (creating) return;
    if (!next) {
      setTyped(null);
      setProblem(null);
      setPrompt(null);
    }
    onOpenChange(next);
  };

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canCreate) return;
    setCreating(true);
    setProblem(null);
    const creation = createNamedTokenAction(name.trim()).catch(
      () => ({ ok: false, reason: 'failed' }) as const
    );
    const wasCopied = await copyFetched(() =>
      creation.then((made) => (made.ok ? made.prompt : null))
    );
    const made = await creation;
    setCreating(false);
    if (!made.ok) return setProblem(made.reason);
    setCopied(wasCopied);
    setPrompt(made.prompt);
    // The list behind the dialog has the new token at once.
    router.refresh();
  };

  const copyAgain = async () => {
    if (prompt !== null) setCopied(await copyFetched(async () => prompt));
  };

  return (
    <Dialog open={open} onOpenChange={change}>
      <DialogContent aria-describedby={undefined} className="max-w-[460px]">
        <DialogTitle>Create token</DialogTitle>
        {prompt === null ? (
          <form onSubmit={onSubmit} noValidate className="m-0 flex flex-col gap-5">
            <Field
              autoFocus
              label="Name"
              value={name}
              hint="So you can tell your tokens apart, for example Claude Code, work laptop"
              error={
                tooLong
                  ? 'Use 60 characters or fewer.'
                  : problem === 'taken' && 'You already have a token with this name.'
              }
              onChange={(e) => {
                setTyped(e.target.value);
                setProblem(null);
              }}
            />
            {problem === 'failed' && (
              <span role="alert" className="text-label text-critical">
                Could not create the token. Try again.
              </span>
            )}
            <div className="flex justify-end gap-2">
              <DialogClose asChild>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={creating}
                  className="h-9 px-3 text-body"
                >
                  Cancel
                </Button>
              </DialogClose>
              <Button
                type="submit"
                disabled={!canCreate}
                aria-busy={creating}
                className="disabled:opacity-40"
              >
                {creating ? 'Creating…' : 'Create and copy setup prompt'}
              </Button>
            </div>
          </form>
        ) : (
          <>
            {copied ? (
              <span role="status" className="text-pretty">
                Copied. Paste it into Claude Code, in the app or the terminal.
              </span>
            ) : (
              <span role="alert" className="text-critical">
                Could not copy. Try again.
              </span>
            )}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" className="px-3.5" onClick={copyAgain}>
                Copy again
              </Button>
              <Button type="button" onClick={() => change(false)}>
                Done
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default CreateTokenDialog;
