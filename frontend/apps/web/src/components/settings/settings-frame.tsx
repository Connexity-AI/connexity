import Link from 'next/link';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import type { FC, ReactNode } from 'react';

/**
 * Workspace settings (designs/screens/Connexity Settings.dc.html). Alerts is its only
 * section so far: the design's other sections are not built (CLAUDE.md rule 14).
 */
export const SettingsFrame: FC<{ workspace: string; children: ReactNode }> = ({
  workspace,
  children,
}) => (
  <div className="flex max-w-[1120px] flex-col gap-6">
    <div className="flex min-h-10 flex-col justify-center">
      <h1 className="m-0 text-title font-medium text-ink">Settings</h1>
    </div>
    <div className="grid grid-cols-1 items-start gap-8 md:grid-cols-[176px_minmax(0,1fr)]">
      <nav aria-label="Settings sections" className="flex flex-col gap-0.5">
        <Link
          href={UrlGenerator.alerts(workspace)}
          aria-current="page"
          className="flex h-9 items-center rounded-md bg-wash px-3 text-ink no-underline"
        >
          Alerts
        </Link>
      </nav>
      <div className="min-w-0">{children}</div>
    </div>
  </div>
);
