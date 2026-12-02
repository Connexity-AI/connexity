import ErrorBoundarySuspense from '@/components/common/error-boundary-suspense';
import { AlertsList } from '@/components/settings/alerts-list';
import { SettingsFrame } from '@/components/settings/settings-frame';
import { AlertsService } from '@/client/sdk.gen';

import type { FC } from 'react';

const Alerts: FC<{ workspace: string }> = async ({ workspace }) => {
  const { data } = await AlertsService.readAlerts();
  if (!data) throw new Error('The alerts could not be loaded.');
  return <AlertsList workspace={workspace} page={data} />;
};

interface Props {
  params: Promise<{ workspace: string }>;
}

/** Settings › Alerts (plans/2026-12-02-alerts-screens.md). */
const SettingsPage: FC<Props> = async ({ params }) => {
  const { workspace } = await params;
  return (
    <SettingsFrame workspace={workspace}>
      <ErrorBoundarySuspense fallback={null}>
        <Alerts workspace={workspace} />
      </ErrorBoundarySuspense>
    </SettingsFrame>
  );
};

export default SettingsPage;
