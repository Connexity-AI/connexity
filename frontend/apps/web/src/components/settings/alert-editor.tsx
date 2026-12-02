'use client';

import { useEffect, useMemo, useState, useTransition } from 'react';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { Check, OctagonAlert } from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';
import { cn } from '@workspace/ui/lib/utils';

import { previewAlertAction, saveAlertAction, testAlertAction } from '@/actions/alerts';
import { since } from '@/components/settings/alerts-list';

import type {
  AlertChoicesPublic,
  AlertDetailPublic,
  AlertPreviewPublic,
  AlertWrite,
  ChannelGroupPublic,
} from '@/client/types.gen';
import type { FC, ReactNode } from 'react';

type Event = 'new' | 'reopened' | 'spiking';
type Severity = 'critical' | 'warning';
type Often = 'hour' | 'day' | 'week';

const EVENTS: { value: Event; label: string }[] = [
  { value: 'new', label: 'New' },
  { value: 'reopened', label: 'Reopened' },
  { value: 'spiking', label: 'Spiking' },
];
const EVENT_LABEL: Record<string, string> = {
  new: 'New',
  reopened: 'Reopened',
  spiking: 'Spiking',
  fixed: 'Fixed',
  burst: 'Many at once',
};
// Over about 2 a day the preview suggests a narrower alert (the design).
const A_LOT_PER_DAY = 2;

const toggle = <T,>(list: T[], value: T) =>
  list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

const Chip: FC<{ on: boolean; onClick: () => void; children: ReactNode }> = ({
  on,
  onClick,
  children,
}) => (
  <button
    type="button"
    aria-pressed={on}
    onClick={onClick}
    className={cn(
      'flex h-8 cursor-pointer items-center gap-1.5 rounded-full border px-3 text-label',
      on
        ? 'border-accent bg-accent text-on-accent'
        : 'border-border-control bg-transparent text-ink hover:bg-wash'
    )}
  >
    {on && <Check className="size-3.5" aria-hidden />}
    {children}
  </button>
);

const Part: FC<{ title: string; children: ReactNode }> = ({ title, children }) => (
  <div className="flex flex-col gap-2 border-t border-hairline px-6 py-4">
    <span className="text-label font-medium text-ink-secondary">{title}</span>
    {children}
  </div>
);

const NumberField: FC<{
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}> = ({ label, value, onChange, placeholder }) => (
  <input
    aria-label={label}
    inputMode="numeric"
    value={value}
    placeholder={placeholder}
    onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 4))}
    className="h-8 w-14 rounded-md border border-border-control bg-surface-0 px-2 text-center text-body text-ink outline-none"
  />
);

interface Props {
  workspace: string;
  alert: AlertDetailPublic | null;
  choices: AlertChoicesPublic;
  channels: ChannelGroupPublic[];
  /** From an issue's "Alert me about this issue". */
  namedIssue: string | null;
}

/**
 * One alert (designs/screens/Connexity Alerts.dc.html, B6 and B7): the sentence, the
 * four parts, the preview as parts change, and once saved a test and what it sent.
 */
export const AlertEditor: FC<Props> = ({ workspace, alert, choices, channels, namedIssue }) => {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [when, setWhen] = useState<Event[]>(
    (alert?.when as Event[] | undefined) ?? ['new', 'reopened']
  );
  const [calls, setCalls] = useState(String(alert?.spike_calls ?? 5));
  const [share, setShare] = useState(
    alert ? (alert.spike_share == null ? '' : String(alert.spike_share)) : '20'
  );
  const [hours, setHours] = useState(String(alert?.spike_hours ?? 24));
  const [often, setOften] = useState<Often>((alert?.how_often as Often | undefined) ?? 'day');
  const [severities, setSeverities] = useState<Severity[]>(
    (alert?.severities as Severity[] | undefined) ?? []
  );
  const [agents, setAgents] = useState<string[]>(alert?.agent_ids ?? []);
  const [kinds, setKinds] = useState<string[]>(alert?.kinds ?? []);
  const [issues, setIssues] = useState<string[]>(
    alert?.issue_ids ?? (namedIssue ? [namedIssue] : [])
  );
  const [named, setNamed] = useState(issues.length > 0);
  const [where, setWhere] = useState<string[]>(
    (alert?.where ?? []).map((w) => `${w.connection_id}/${w.channel_id}`)
  );
  const [preview, setPreview] = useState<AlertPreviewPublic | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [tested, setTested] = useState<string | null>(null);

  const body: AlertWrite = useMemo(
    () => ({
      when,
      spike_calls: Number(calls) || 1,
      ...(share === '' ? { no_spike_share: true } : { spike_share: Number(share) || 1 }),
      spike_hours: Math.min(Number(hours) || 1, 168),
      how_often: often,
      severities: named ? [] : severities,
      agent_ids: named ? [] : agents,
      kinds: named ? [] : kinds,
      issue_ids: named ? issues : [],
      where: where.map((key) => {
        const [connection_id, channel_id] = key.split('/');
        const name = channels
          .find((g) => g.connection_id === connection_id)
          ?.channels.find((c) => c.id === channel_id)?.name;
        // The name is trusted for the preview only; saving names it from Slack.
        return {
          connection_id: connection_id ?? '',
          channel_id: channel_id ?? '',
          channel_name: name ?? null,
        };
      }),
    }),
    [when, calls, share, hours, often, severities, agents, kinds, issues, named, where, channels]
  );

  // The preview follows the parts, after a short pause in typing. Saves nothing.
  useEffect(() => {
    const timer = setTimeout(async () => {
      const result = await previewAlertAction(body);
      if (result.ok) setPreview(result.preview);
    }, 300);
    return () => clearTimeout(timer);
  }, [body]);

  const save = () => {
    setFailure(null);
    startTransition(async () => {
      const result = await saveAlertAction(workspace, alert?.id ?? null, body);
      if (!result.ok) return setFailure(result.message);
      if (!alert) router.push(UrlGenerator.alert(workspace, result.alert.id));
      else router.refresh();
    });
  };

  const sendTest = () => {
    if (!alert) return;
    setTested(null);
    startTransition(async () => {
      const result = await testAlertAction(alert.id);
      setTested(
        result.ok
          ? `Sent a test to ${result.channels.map((c) => `#${c}`).join(', ')}`
          : result.message
      );
    });
  };

  const spiking = when.includes('spiking');
  const aLot =
    preview != null &&
    preview.critical_only != null &&
    preview.messages > A_LOT_PER_DAY * 30 &&
    preview.critical_only < preview.messages;
  const most = Math.max(1, ...(preview?.by_day ?? []).map((d) => d.messages));

  return (
    <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="rounded-xl border border-hairline bg-surface-1">
        <div className="px-6 py-5 text-body-lg text-pretty text-ink">
          {preview?.sentence ?? alert?.sentence ?? ' '}
        </div>

        <Part title="When">
          <div className="flex flex-wrap gap-2">
            {EVENTS.map((e) => (
              <Chip
                key={e.value}
                on={when.includes(e.value)}
                onClick={() => setWhen((w) => toggle(w, e.value))}
              >
                {e.label}
              </Chip>
            ))}
          </div>
          {spiking && (
            <div className="flex flex-wrap items-center gap-2 text-ink">
              Spiking: at least
              <NumberField label="Calls" value={calls} onChange={setCalls} />
              calls and
              <NumberField label="Share" value={share} onChange={setShare} placeholder="any" />% of
              the agent&apos;s calls in
              <NumberField label="Hours" value={hours} onChange={setHours} />
              hours
            </div>
          )}
        </Part>

        <Part title="Which issues">
          {named ? (
            <div className="flex flex-col gap-1">
              {choices.issues.map((issue) => (
                <label key={issue.id} className="flex items-center gap-2 text-ink">
                  <input
                    type="checkbox"
                    checked={issues.includes(issue.id)}
                    onChange={() => setIssues((list) => toggle(list, issue.id))}
                  />
                  {issue.name}
                </label>
              ))}
              {choices.issues.length === 0 && (
                <span className="text-ink-secondary">No open issues to name.</span>
              )}
              <button
                type="button"
                onClick={() => {
                  setNamed(false);
                  setIssues([]);
                }}
                className="self-start border-0 bg-transparent p-0 text-label text-ink-secondary underline"
              >
                Choose by severity, agent and kind instead
              </button>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-16 text-label text-ink-secondary">Severity</span>
                {(['critical', 'warning'] as Severity[]).map((s) => (
                  <Chip
                    key={s}
                    on={severities.includes(s)}
                    onClick={() => setSeverities((list) => toggle(list, s))}
                  >
                    {s === 'critical' ? 'Critical' : 'Warning'}
                  </Chip>
                ))}
                {severities.length === 0 && <span className="text-label text-ink-muted">any</span>}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-16 text-label text-ink-secondary">Agents</span>
                {choices.agents.map((a) => (
                  <Chip
                    key={a.id}
                    on={agents.includes(a.id)}
                    onClick={() => setAgents((list) => toggle(list, a.id))}
                  >
                    {a.name}
                  </Chip>
                ))}
                {agents.length === 0 && (
                  <span className="text-label text-ink-muted">any, also later ones</span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-16 text-label text-ink-secondary">Kind</span>
                <select
                  aria-label="Add a kind of issue"
                  value=""
                  onChange={(e) => e.target.value && setKinds((k) => toggle(k, e.target.value))}
                  className="h-8 rounded-md border border-border-control bg-surface-0 px-2 text-label text-ink"
                >
                  <option value="">{kinds.length ? 'Add a kind…' : 'any'}</option>
                  {choices.kinds
                    .filter((k) => !kinds.includes(k.id))
                    .map((k) => (
                      <option key={k.id} value={k.id}>
                        {k.name}
                      </option>
                    ))}
                </select>
                {kinds.map((key) => (
                  <Chip key={key} on onClick={() => setKinds((k) => toggle(k, key))}>
                    {choices.kinds.find((k) => k.id === key)?.name ?? key}
                  </Chip>
                ))}
              </div>
              <button
                type="button"
                onClick={() => setNamed(true)}
                className="self-start border-0 bg-transparent p-0 text-label text-ink-secondary underline"
              >
                Choose named issues instead
              </button>
            </div>
          )}
        </Part>

        <Part title="Where">
          {channels.length === 0 && (
            <span className="text-ink-secondary">No Slack this workspace may use.</span>
          )}
          {channels.map((group) => (
            <div key={group.connection_id} className="flex flex-col gap-1">
              <span className="text-label text-ink-secondary">{group.name}</span>
              {group.error && <span className="text-label text-warning">{group.error}</span>}
              <div className="flex flex-wrap gap-2">
                {group.channels.map((c) => {
                  const key = `${group.connection_id}/${c.id}`;
                  return (
                    <Chip
                      key={key}
                      on={where.includes(key)}
                      onClick={() => setWhere((w) => toggle(w, key))}
                    >
                      #{c.name}
                      {c.private && <span className="opacity-70">private</span>}
                    </Chip>
                  );
                })}
              </div>
            </div>
          ))}
          <span className="text-label text-ink-muted">
            Private channels show once Connexity is invited to them in Slack.
          </span>
        </Part>

        {spiking && (
          <Part title="How often">
            <div className="flex flex-wrap items-center gap-2 text-ink">
              Spiking at most once per issue per
              {(['hour', 'day', 'week'] as Often[]).map((o) => (
                <Chip key={o} on={often === o} onClick={() => setOften(o)}>
                  {o}
                </Chip>
              ))}
            </div>
            <span className="text-label text-ink-muted">New and Reopened always send.</span>
          </Part>
        )}

        <div className="flex flex-wrap items-center gap-3 border-t border-hairline px-6 py-4">
          <Button type="button" disabled={isPending} onClick={save}>
            Save
          </Button>
          {alert && (
            <Button
              type="button"
              variant="secondary"
              disabled={isPending}
              onClick={sendTest}
              className="px-3.5"
            >
              Send a test
            </Button>
          )}
          {tested && (
            <span role="status" className="text-label text-ink-secondary">
              {tested}
            </span>
          )}
          {failure && (
            <span role="alert" className="flex items-center gap-1.5 text-label text-critical">
              <OctagonAlert className="size-3.5" aria-hidden />
              {failure}
            </span>
          )}
        </div>

        {alert && (
          <div className="border-t border-hairline px-6 py-4">
            <span className="text-label font-medium text-ink-secondary">What it sent</span>
            {alert.sent.length === 0 ? (
              <p className="m-0 mt-2 text-ink-secondary">Nothing sent yet.</p>
            ) : (
              <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
                {alert.sent.map((n, i) => (
                  <li key={i} className="flex flex-wrap items-baseline gap-x-2 text-label">
                    <span suppressHydrationWarning className="text-ink-muted">
                      {since(n.at)}
                    </span>
                    <span className="text-ink">
                      {n.event === 'burst'
                        ? `${n.events} events at once`
                        : `${EVENT_LABEL[n.event] ?? n.event}: ${n.issue ?? 'an issue'}`}
                    </span>
                    <span className="text-ink-secondary">#{n.channel}</span>
                    <span
                      className={cn(n.state === 'sent' ? 'text-ink-secondary' : 'text-critical')}
                    >
                      {n.state === 'sent' ? 'Sent' : `Not sent: ${n.reason ?? n.state}`}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>

      <aside className="flex flex-col gap-3 rounded-xl border border-hairline bg-surface-1 px-5 py-4">
        <span className="text-label font-medium text-ink-secondary">Preview</span>
        <span className="text-pretty text-ink">
          {preview ? preview.summary.split('. An estimate')[0] + '.' : 'Working it out…'}
        </span>
        {preview && (
          <>
            <div className="flex h-10 items-end gap-px" aria-hidden>
              {preview.by_day.map((d) => (
                <span
                  key={d.day}
                  title={`${d.day}: ${d.messages}`}
                  className="flex-1 rounded-sm bg-ink-secondary"
                  style={{
                    height: `${Math.max(2, (d.messages / most) * 40)}px`,
                    opacity: d.messages ? 1 : 0.2,
                  }}
                />
              ))}
            </div>
            <div className="flex justify-between text-label text-ink-muted">
              <span>30 days ago</span>
              <span>today · most {most} a day</span>
            </div>
            {aLot && (
              <div className="flex flex-col gap-1 text-label text-ink">
                <span>That&apos;s a lot. Critical only would be {preview.critical_only}.</span>
                <button
                  type="button"
                  onClick={() => {
                    setNamed(false);
                    setSeverities(['critical']);
                  }}
                  className="self-start border-0 bg-transparent p-0 text-label text-ink underline"
                >
                  Critical only
                </button>
              </div>
            )}
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {preview.by_issue.slice(0, 6).map((i) => (
                <li key={i.issue_id} className="flex justify-between gap-3 text-label">
                  <span className="truncate text-ink">{i.title}</span>
                  <span className="tabular-nums text-ink-secondary">{i.messages}</span>
                </li>
              ))}
            </ul>
            <span className="text-label text-ink-muted">
              An estimate: past calls counted as if they had just happened.
            </span>
          </>
        )}
      </aside>
    </div>
  );
};
