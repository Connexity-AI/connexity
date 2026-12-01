import { Brand } from '@/components/common/brand';

import type { FC, ReactNode } from 'react';

interface Props {
  title: ReactNode;
  line?: string;
  children?: ReactNode;
  /** The strip under the card's body. */
  footer?: ReactNode;
}

/** The page an assistant opens (designs/screens/Connexity Sign in.dc.html, "connect"). */
export const ConnectCard: FC<Props> = ({ title, line, children, footer }) => (
  <div className="flex min-h-screen w-full flex-col items-center gap-6 bg-surface-0 px-4 pt-[clamp(32px,10vh,96px)] pb-12">
    <Brand />
    <main className="w-full max-w-[440px] overflow-hidden rounded-xl border border-hairline bg-surface-1">
      <div className="flex flex-col gap-6 p-5 sm:p-8">
        <div className="flex flex-col gap-1">
          <h1 className="m-0 text-title font-medium text-pretty wrap-anywhere text-ink">{title}</h1>
          {line && <p className="m-0 text-body text-ink-secondary">{line}</p>}
        </div>
        {children}
      </div>
      {footer && (
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-hairline px-5 py-3 sm:px-8">
          {footer}
        </div>
      )}
    </main>
  </div>
);

export default ConnectCard;
