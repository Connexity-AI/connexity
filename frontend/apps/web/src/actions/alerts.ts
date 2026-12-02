'use server';

import { revalidatePath } from 'next/cache';

import { AlertsService, IssuesService } from '@/client/sdk.gen';
import { getApiErrorMessage } from '@/utils/error';

import type {
  AlertDetailPublic,
  AlertPreviewPublic,
  AlertWrite,
  IssuePagePublic,
} from '@/client/types.gen';

type Failed = { ok: false; message: string };

const failed = (error: unknown): Failed => ({ ok: false, message: getApiErrorMessage(error) });

/** What the parts would have sent in the last 30 days. Saves nothing. */
export const previewAlertAction = async (
  body: AlertWrite
): Promise<{ ok: true; preview: AlertPreviewPublic } | Failed> => {
  const { data, error } = await AlertsService.previewAlert({ body });
  return data ? { ok: true, preview: data } : failed(error);
};

export const saveAlertAction = async (
  workspace: string,
  alertId: string | null,
  body: AlertWrite
): Promise<{ ok: true; alert: AlertDetailPublic } | Failed> => {
  const { data, error } = alertId
    ? await AlertsService.updateAlert({ path: { alert_id: alertId }, body })
    : await AlertsService.createAlert({ body });
  revalidatePath(`/${workspace}/settings`);
  return data ? { ok: true, alert: data } : failed(error);
};

export const setAlertOnAction = async (
  workspace: string,
  alertId: string,
  enabled: boolean
): Promise<{ ok: true } | Failed> => {
  const { data, error } = await AlertsService.updateAlert({
    path: { alert_id: alertId },
    body: { enabled },
  });
  revalidatePath(`/${workspace}/settings`);
  return data ? { ok: true } : failed(error);
};

export const deleteAlertAction = async (
  workspace: string,
  alertId: string
): Promise<{ ok: true } | Failed> => {
  const { response, error } = await AlertsService.deleteAlert({ path: { alert_id: alertId } });
  revalidatePath(`/${workspace}/settings`);
  return response?.status === 204 ? { ok: true } : failed(error);
};

export const testAlertAction = async (
  alertId: string
): Promise<{ ok: true; channels: string[] } | Failed> => {
  const { data, error } = await AlertsService.testAlert({ path: { alert_id: alertId } });
  return data ? { ok: true, channels: data.channels } : failed(error);
};

/** A test of the parts as they are, saved or not (the design's "Send a test"). */
export const testDraftAlertAction = async (
  body: AlertWrite
): Promise<{ ok: true; channels: string[] } | Failed> => {
  const { data, error } = await AlertsService.testDraft({ body });
  return data ? { ok: true, channels: data.channels } : failed(error);
};

export const muteIssueAction = async (
  workspace: string,
  issueId: string,
  duration: 'day' | 'week' | 'until_unmuted' | 'unmute'
): Promise<{ ok: true; issue: IssuePagePublic } | Failed> => {
  const { data, error } = await IssuesService.muteIssue({
    path: { issue_id: issueId },
    body: { duration },
  });
  revalidatePath(`/${workspace}/issues/${issueId}`);
  return data ? { ok: true, issue: data } : failed(error);
};
