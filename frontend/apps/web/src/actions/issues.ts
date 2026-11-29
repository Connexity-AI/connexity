'use server';

import { revalidatePath } from 'next/cache';

import { IssuesService } from '@/client/sdk.gen';

import type { ApiResult } from '@/types/api';

/** Archive an issue: a person's decision, with a reason and how long. */
export const archiveIssueAction = async (
  workspace: string,
  issueId: string,
  reason: string,
  duration: 'until_spike' | 'forever'
): Promise<ApiResult> => {
  const apiResponse = await IssuesService.setIssueState({
    path: { issue_id: issueId },
    body: { state: 'archived', reason, duration },
  });
  const { response: _, ...result } = apiResponse;
  revalidatePath(`/${workspace}/issues/${issueId}`);
  return result;
};

/** Undo false-positive marks, or bring back flags the model dismissed: each counts again. */
export const countAgainAction = async (
  workspace: string,
  issueId: string,
  findingIds: string[],
  callIds: string[]
): Promise<ApiResult> => {
  const apiResponse = await IssuesService.countAgain({
    path: { issue_id: issueId },
    body: { finding_ids: findingIds, call_ids: callIds },
  });
  const { response: _, ...result } = apiResponse;
  revalidatePath(`/${workspace}/issues/${issueId}`);
  return result;
};
