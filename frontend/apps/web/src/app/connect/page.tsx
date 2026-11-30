import { connectionQuery, connectionRequest } from '@/lib/connection-request';
import { GoogleSignIn } from '@/components/auth/google-sign-in';
import { Approval } from '@/components/connect/approval';
import { ConnectCard } from '@/components/connect/connect-card';
import { SignInFirst } from '@/components/connect/sign-in-first';
import { AssistantConnectionService, AuthService, UsersService } from '@/client/sdk.gen';

import type { UserPublic } from '@/client/types.gen';
import type { Metadata } from 'next';
import type { FC } from 'react';

interface Props {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export const metadata: Metadata = {
  title: 'Connect an assistant · Connexity',
  robots: { index: false, follow: false },
};

/** Who is signed in, if anyone; a request without a session is refused, not an error. */
const signedIn = async (): Promise<UserPublic | undefined> => {
  try {
    const result = await UsersService.readUserMe();
    return result.data ?? undefined;
  } catch {
    return undefined;
  }
};

/**
 * Where a person answers an assistant that asks to connect. The backend's
 * `/oauth/authorize` sends the browser here with the assistant's request, which every
 * step checks again (plans/2026-11-30-connect-another-assistant.md).
 */
const ConnectPage: FC<Props> = async ({ searchParams }) => {
  const params = await searchParams;
  const request = connectionRequest(params);
  const asked = await AssistantConnectionService.readRequest({ query: request });

  if (!asked.data) {
    // A backend that could not answer is an error like any other, not a dead request.
    if (asked.response?.status !== 400) throw new Error('The request could not be read.');
    return (
      <ConnectCard
        title="This connection request no longer works"
        line="Start again from your assistant."
      />
    );
  }

  const { assistant } = asked.data;
  const person = await signedIn();
  if (person)
    return (
      <Approval
        request={request}
        assistant={assistant}
        person={{ name: person.full_name?.trim() ?? '', email: person.email }}
      />
    );

  const offered = await AuthService.googleStatus();
  return (
    <SignInFirst
      request={request}
      assistant={assistant}
      canReset={offered.data?.password_reset === true}
      google={
        <GoogleSignIn failed={params.error === 'google'} connect={connectionQuery(request)} />
      }
    />
  );
};

export default ConnectPage;
