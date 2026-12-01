'use client';

import { useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';

import { Button } from '@workspace/ui/components/ui/button';

import { cancelConnectionAction } from '@/actions/assistant-connection';
import { loginAction, signUpAction } from '@/actions/auth';
import { Field } from '@/components/auth/field';
import { ConnectCard } from '@/components/connect/connect-card';
import { useAnswer } from '@/components/connect/use-answer';
import { isSuccessApiResult } from '@/utils/api';

import type { ConnectionRequest } from '@/client/types.gen';
import type { FC, FormEvent, ReactNode } from 'react';

const PASSWORD_MIN_LENGTH = 8;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type FormError = 'credentials' | 'emailTaken' | 'invalidEmail' | 'shortPassword' | 'other';

interface Props {
  request: ConnectionRequest;
  assistant: string;
  /** The deployment can send the reset email; without it there is no link. */
  canReset: boolean;
  /** "Continue with Google", or nothing on a deployment without it. */
  google: ReactNode;
}

const link = 'cursor-pointer border-0 bg-transparent p-0 text-label underline';

/** Sign in or create an account, then approve (frames 2a to 3h). */
export const SignInFirst: FC<Props> = ({ request, assistant, canReset, google }) => {
  const router = useRouter();
  const [isNew, setIsNew] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<FormError | null>(null);
  const [message, setMessage] = useState('');
  const [isPending, startTransition] = useTransition();
  const answer = useAnswer();

  const show = (signUp: boolean) => {
    setIsNew(signUp);
    setPassword('');
    setError(null);
  };

  const create = () => {
    if (!EMAIL_PATTERN.test(email.trim())) return setError('invalidEmail');
    if (password.length < PASSWORD_MIN_LENGTH) return setError('shortPassword');
    if (!name.trim()) return;
    startTransition(async () => {
      const result = await signUpAction({
        full_name: name.trim(),
        email: email.trim(),
        password,
      });
      if (result.ok) return router.refresh();
      setError(result.reason);
      setMessage(result.message);
    });
  };

  const signIn = () => {
    if (!email.trim() || !password) return;
    startTransition(async () => {
      const result = await loginAction({ username: email.trim(), password });
      if (isSuccessApiResult(result)) router.refresh();
      else setError('credentials');
    });
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (isPending) return;
    if (isNew) create();
    else signIn();
  };

  const emailError =
    error === 'emailTaken' ? (
      <>
        An account already uses this email.{' '}
        <button type="button" onClick={() => show(false)} className={`${link} text-critical`}>
          Sign in instead
        </button>
      </>
    ) : error === 'invalidEmail' ? (
      'Enter a valid email address.'
    ) : undefined;

  return (
    <ConnectCard
      title={`${assistant} wants to connect to Connexity`}
      line={isNew ? 'Create an account to continue.' : 'Sign in to continue.'}
      footer={
        <>
          <span className="text-label text-ink-secondary">
            {isNew ? 'Already have an account? ' : 'New to Connexity? '}
            <button type="button" onClick={() => show(!isNew)} className={`${link} text-ink`}>
              {isNew ? 'Sign in' : 'Create an account'}
            </button>
          </span>
          <button
            type="button"
            disabled={answer.busy}
            onClick={() => void answer.send(() => cancelConnectionAction(request))}
            className="ml-auto h-8 cursor-pointer rounded-md border-0 bg-transparent px-3 text-label text-ink-secondary hover:bg-wash hover:text-ink"
          >
            Cancel
          </button>
        </>
      }
    >
      {google}
      <form onSubmit={onSubmit} noValidate className="m-0 flex flex-col gap-4">
        {isNew && (
          <Field
            label="Name"
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        )}
        <Field
          label={isNew ? 'Work email' : 'Email'}
          type="email"
          autoComplete="email"
          value={email}
          error={emailError}
          onChange={(e) => {
            setEmail(e.target.value);
            setError(null);
          }}
        />
        <Field
          label="Password"
          type="password"
          autoComplete={isNew ? 'new-password' : 'current-password'}
          value={password}
          hint={isNew ? 'At least 8 characters' : undefined}
          error={error === 'shortPassword' ? 'Use at least 8 characters.' : undefined}
          labelAction={
            !isNew &&
            canReset && (
              <Link
                href={UrlGenerator.forgotPassword()}
                className="text-label text-ink-secondary no-underline hover:text-ink hover:underline"
              >
                Forgot password?
              </Link>
            )
          }
          onChange={(e) => {
            setPassword(e.target.value);
            setError(null);
          }}
        />
        <div className="flex flex-col gap-2 pt-2">
          {(error === 'credentials' || error === 'other' || answer.failed) && (
            <span role="alert" className="text-label text-critical">
              {error === 'credentials'
                ? 'That email and password don’t match.'
                : error === 'other'
                  ? message
                  : 'That did not go through. Try again.'}
            </span>
          )}
          <Button type="submit" className="h-10 w-full" disabled={isPending || answer.busy}>
            {isNew ? 'Create account' : 'Sign in'}
          </Button>
        </div>
      </form>
    </ConnectCard>
  );
};

export default SignInFirst;
