'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { Button } from '@workspace/ui/components/ui/button';
import { cn } from '@workspace/ui/lib/utils';

import { copyFetched } from '@/lib/copy-fetched';
import { createSetupPromptAction } from '@/actions/personal-access-tokens';
import { CopyField } from '@/components/readiness/copy-field';

import type { FC, ReactNode } from 'react';

const COPIED_FOR_MS = 2000;
/** While no assistant is connected, Readiness is reloaded this often so step 1 ticks. */
const REFRESH_EVERY_MS = 5000;

const TABS = [
  { id: 'code', label: 'Claude Code' },
  { id: 'web', label: 'Claude.ai or ChatGPT' },
] as const;

type Tab = (typeof TABS)[number]['id'];
type PromptState = 'idle' | 'copied' | 'error';

/** Reload the page's server data every few seconds while mounted, visible and wanted. */
const useRefreshWhileOpen = (wanted: boolean) => {
  const router = useRouter();
  useEffect(() => {
    if (!wanted) return;
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') router.refresh();
    }, REFRESH_EVERY_MS);
    const onShow = () => {
      if (document.visibilityState === 'visible') router.refresh();
    };
    document.addEventListener('visibilitychange', onShow);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', onShow);
    };
  }, [router, wanted]);
};

const Step: FC<{ number: number; children: ReactNode }> = ({ number, children }) => (
  <div className="grid grid-cols-[24px_minmax(0,1fr)] items-start gap-3">
    <span className="flex size-6 items-center justify-center rounded-full bg-unchecked-bg text-label font-medium text-ink-secondary">
      {number}
    </span>
    <div className="flex min-w-0 flex-col gap-2 leading-6">{children}</div>
  </div>
);

interface Props {
  mcpUrl: string;
  /** Whether an assistant of the workspace has connected before: the panel is then the
   * bare way to connect one more, without the setup's steps. */
  connectedBefore: boolean;
}

/**
 * How to connect an assistant, in Work's panel (designs/screens/Connexity Work.dc.html;
 * Connexity Assistant Connect, frames 6a to 6h).
 */
export const ConnectAssistant: FC<Props> = ({ mcpUrl, connectedBefore }) => {
  const [tab, setTab] = useState<Tab>('code');
  const [prompt, setPrompt] = useState<PromptState>('idle');
  const [isCopying, setIsCopying] = useState(false);
  useRefreshWhileOpen(!connectedBefore);

  useEffect(() => {
    if (prompt !== 'copied') return;
    const timer = setTimeout(() => setPrompt('idle'), COPIED_FOR_MS);
    return () => clearTimeout(timer);
  }, [prompt]);

  const copyPrompt = async () => {
    setIsCopying(true);
    const copied = await copyFetched(() => createSetupPromptAction());
    setIsCopying(false);
    setPrompt(copied ? 'copied' : 'error');
  };

  const copyButton = (
    <span className="flex flex-col items-start gap-2">
      <Button
        type="button"
        onClick={copyPrompt}
        disabled={isCopying}
        className="h-9 min-w-[168px] px-4"
      >
        {prompt === 'copied' ? 'Copied' : 'Copy setup prompt'}
      </Button>
      {prompt === 'error' ? (
        <span role="alert" className="text-label text-pretty text-critical">
          Could not create the setup prompt. Try again.
        </span>
      ) : (
        <span className="text-label text-pretty text-ink-muted">
          Creates a personal access token for you. You can revoke it in{' '}
          <Link href={UrlGenerator.account()} className="text-ink-secondary">
            Account
          </Link>
          .
        </span>
      )}
    </span>
  );

  return (
    <div className="flex flex-col gap-4">
      <div role="tablist" className="flex gap-5 border-b border-hairline">
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={cn(
              '-mb-px cursor-pointer border-0 border-b bg-transparent px-0 pb-2 text-label',
              tab === id ? 'border-ink text-ink' : 'border-transparent text-ink-secondary'
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'code' &&
        (connectedBefore ? (
          <div role="tabpanel" className="flex flex-col items-start gap-2.5">
            <span className="text-pretty text-ink-secondary">
              Paste this into Claude Code, in the app or the terminal.
            </span>
            {copyButton}
            <span className="text-label text-pretty text-ink-secondary">
              Already connected on that machine? The prompt replaces that connection.
            </span>
          </div>
        ) : (
          <div role="tabpanel" className="flex flex-col gap-4">
            <Step number={1}>
              <span>Copy the setup prompt</span>
              {copyButton}
            </Step>
            <Step number={2}>
              <span className="text-pretty">
                Paste it into Claude Code, in the app or the terminal
              </span>
            </Step>
          </div>
        ))}

      {tab === 'web' &&
        (connectedBefore ? (
          <div role="tabpanel" className="flex flex-col gap-2.5">
            <span className="text-ink-secondary">Settings → Connectors → Add custom connector</span>
            <CopyField value={mcpUrl} />
            <span className="text-ink-secondary">then click Connect and sign in.</span>
          </div>
        ) : (
          <div role="tabpanel" className="flex flex-col gap-4">
            <Step number={1}>
              <span>Copy the Connexity MCP address</span>
              <CopyField value={mcpUrl} />
            </Step>
            <Step number={2}>
              <span className="flex flex-col gap-0.5">
                <span>Add it as a custom connector</span>
                <span className="text-label text-pretty text-ink-secondary">
                  Settings → Connectors → Add custom connector
                </span>
              </span>
            </Step>
            <Step number={3}>
              <span>Sign in to Connexity when it asks</span>
            </Step>
          </div>
        ))}

      {!connectedBefore && (
        <span className="text-pretty text-ink-secondary">
          From here on, your assistant does the setup with you.
        </span>
      )}
    </div>
  );
};

export default ConnectAssistant;
