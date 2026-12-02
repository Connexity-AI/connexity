import ErrorBoundarySuspense from '@/components/common/error-boundary-suspense';
import { AlertEditor } from '@/components/settings/alert-editor';
import { SettingsFrame } from '@/components/settings/settings-frame';
import { AlertsService } from '@/client/sdk.gen';

import type { FC } from 'react';

const NewAlert: FC<{ workspace: string; issue: string | null }> = async ({ workspace, issue }) => {
  const [choices, channels] = await Promise.all([
    AlertsService.readChoices(),
    AlertsService.readChannels(),
  ]);
  if (!choices.data) throw new Error('The choices could not be loaded.');
  return (
    <AlertEditor
      workspace={workspace}
      alert={null}
      choices={choices.data}
      channels={channels.data ?? []}
      namedIssue={issue}
    />
  );
};

interface Props {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<{ issue?: string }>;
}

/** A new alert; from an issue, with that issue named. */
const NewAlertPage: FC<Props> = async ({ params, searchParams }) => {
  const [{ workspace }, { issue }] = await Promise.all([params, searchParams]);
  return (
    <SettingsFrame workspace={workspace}>
      <ErrorBoundarySuspense fallback={null}>
        <NewAlert workspace={workspace} issue={issue ?? null} />
      </ErrorBoundarySuspense>
    </SettingsFrame>
  );
};

export default NewAlertPage;
