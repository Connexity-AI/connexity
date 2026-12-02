import { notFound } from 'next/navigation';

import ErrorBoundarySuspense from '@/components/common/error-boundary-suspense';
import { AlertEditor } from '@/components/settings/alert-editor';
import { SettingsFrame } from '@/components/settings/settings-frame';
import { AlertsService } from '@/client/sdk.gen';

import type { FC } from 'react';

const OneAlert: FC<{ workspace: string; id: string }> = async ({ workspace, id }) => {
  const [alert, choices, channels] = await Promise.all([
    AlertsService.readAlert({ path: { alert_id: id } }),
    AlertsService.readChoices(),
    AlertsService.readChannels(),
  ]);
  if (alert.response?.status === 404 || alert.response?.status === 422) notFound();
  if (!alert.data || !choices.data) throw new Error('The alert could not be loaded.');
  return (
    <AlertEditor
      workspace={workspace}
      alert={alert.data}
      choices={choices.data}
      channels={channels.data ?? []}
      namedIssue={null}
    />
  );
};

interface Props {
  params: Promise<{ workspace: string; id: string }>;
}

/** One alert (plans/2026-12-02-alerts-screens.md). */
const AlertPage: FC<Props> = async ({ params }) => {
  const { workspace, id } = await params;
  return (
    <SettingsFrame workspace={workspace}>
      <ErrorBoundarySuspense fallback={null}>
        <OneAlert workspace={workspace} id={id} />
      </ErrorBoundarySuspense>
    </SettingsFrame>
  );
};

export default AlertPage;
