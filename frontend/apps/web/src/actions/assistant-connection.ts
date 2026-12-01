'use server';

import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { connectionQuery } from '@/lib/connection-request';
import { AssistantConnectionService } from '@/client/sdk.gen';
import { AUTH_COOKIE } from '@/constants/auth';

import type { ConnectionRequest } from '@/client/types.gen';

/** `changed`: signed out since, or the request no longer works; the page shows which. */
export type ConnectionAnswerResult =
  | { ok: true; returnTo: string }
  | { ok: false; reason: 'changed' | 'failed' };

const answered = (
  data: { return_to: string } | undefined,
  status: number | undefined
): ConnectionAnswerResult => {
  if (data) return { ok: true, returnTo: data.return_to };
  const changed = status === 400 || status === 401 || status === 403;
  return { ok: false, reason: changed ? 'changed' : 'failed' };
};

/** The signed-in person allowed the assistant. */
export const allowConnectionAction = async (
  request: ConnectionRequest
): Promise<ConnectionAnswerResult> => {
  try {
    const { data, response } = await AssistantConnectionService.allowRequest({ body: request });
    return answered(data, response?.status);
  } catch {
    return { ok: false, reason: 'failed' };
  }
};

/** The person declined, signed in or not. */
export const cancelConnectionAction = async (
  request: ConnectionRequest
): Promise<ConnectionAnswerResult> => {
  try {
    const { data, response } = await AssistantConnectionService.cancelRequest({ body: request });
    return answered(data, response?.status);
  } catch {
    return { ok: false, reason: 'failed' };
  }
};

/** "Switch account": sign out and come back to the request. */
export const switchAccountForConnectionAction = async (
  request: ConnectionRequest
): Promise<void> => {
  const cookiesList = await cookies();
  cookiesList.delete(AUTH_COOKIE);

  redirect(UrlGenerator.connect(connectionQuery(request)));
};
