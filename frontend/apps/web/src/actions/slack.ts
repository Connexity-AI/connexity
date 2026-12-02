'use server';

import { SlackService } from '@/client/sdk.gen';
import { getApiErrorMessage } from '@/utils/error';

import type { SlackChannels, SlackConnectionPublic } from '@/client/types.gen';

type Failed = { ok: false; message: string };

const failed = (error: unknown): Failed => ({ ok: false, message: getApiErrorMessage(error) });

/** Slack's page where the Admin allows Connexity; reconnecting names the connection. */
export const startSlackConnectAction = async (
  agencyId: string,
  connectionId?: string
): Promise<{ ok: true; url: string } | Failed> => {
  const { data, error } = await SlackService.startConnect({
    path: { agency_id: agencyId },
    body: { connection_id: connectionId ?? null },
  });
  return data ? { ok: true, url: data.url } : failed(error);
};

export const allowSlackWorkspaceAction = async (
  agencyId: string,
  connectionId: string,
  workspaceId: string,
  allowed: boolean
): Promise<{ ok: true; connection: SlackConnectionPublic } | Failed> => {
  const { data, error } = await SlackService.allowWorkspace({
    path: { agency_id: agencyId, connection_id: connectionId, workspace_id: workspaceId },
    body: { allowed },
  });
  return data ? { ok: true, connection: data } : failed(error);
};

export const readSlackChannelsAction = async (
  agencyId: string,
  connectionId: string
): Promise<{ ok: true; channels: SlackChannels } | Failed> => {
  const { data, error } = await SlackService.readChannels({
    path: { agency_id: agencyId, connection_id: connectionId },
  });
  return data ? { ok: true, channels: data } : failed(error);
};

export const sendSlackTestAction = async (
  agencyId: string,
  connectionId: string,
  channelId: string
): Promise<{ ok: true } | Failed> => {
  const { data, error } = await SlackService.sendTest({
    path: { agency_id: agencyId, connection_id: connectionId },
    body: { channel_id: channelId },
  });
  return data ? { ok: true } : failed(error);
};

export const disconnectSlackAction = async (
  agencyId: string,
  connectionId: string
): Promise<{ ok: true } | Failed> => {
  const { response, error } = await SlackService.disconnect({
    path: { agency_id: agencyId, connection_id: connectionId },
  });
  return response?.status === 204 ? { ok: true } : failed(error);
};
