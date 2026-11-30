'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

import type { ConnectionAnswerResult } from '@/actions/assistant-connection';

/**
 * Sends the person's answer and goes on to the assistant. It stays busy while the
 * browser leaves, so nothing can be pressed twice.
 */
export const useAnswer = () => {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  // Back from an assistant that could not be reached, the browser may restore this page as
  // it was left; it can then be answered again.
  useEffect(() => {
    const onShow = (event: PageTransitionEvent) => {
      if (event.persisted) setBusy(false);
    };
    window.addEventListener('pageshow', onShow);
    return () => window.removeEventListener('pageshow', onShow);
  }, []);

  const send = async (answer: () => Promise<ConnectionAnswerResult>): Promise<void> => {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      const result = await answer();
      if (result.ok) {
        window.location.assign(result.returnTo);
        return;
      }
      // Signed out meanwhile, or the request no longer works: the page says which.
      if (result.reason === 'changed') router.refresh();
      else setFailed(true);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  };

  return { busy, failed, send };
};
