'use client';

import { useEffect, useMemo, useState, useTransition } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';

import { UrlGenerator } from '@/common/url-generator/url-generator';
import { Check, ChevronDown, ChevronLeft, X } from 'lucide-react';

import { Button } from '@workspace/ui/components/ui/button';
import { cn } from '@workspace/ui/lib/utils';

import { previewAlertAction, saveAlertAction, testDraftAlertAction } from '@/actions/alerts';
import { sentAt } from '@/components/settings/alert-format';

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
type Part = [string | null, string];
interface Option {
  label: string;
  on: boolean;
  pick: () => void;
}
interface Group {
  label?: string;
  options: Option[];
}

const EVENTS: [Event, string][] = [
  ['new', 'New'],
  ['reopened', 'Reopened'],
  ['spiking', 'Spiking'],
];
const EVENT_LABEL: Record<string, string> = {
  new: 'New',
  reopened: 'Reopened',
  spiking: 'Spiking',
  fixed: 'Fixed',
};
const WINDOWS: [number, string][] = [
  [1, '1 hour'],
  [24, '24 hours'],
  [168, '7 days'],
];
// Over 2 a day the preview suggests Critical only (the design's `pvLot`).
const A_LOT = 60;
const DIGITS = /\D/g;

const toggle = <T,>(list: T[], value: T) =>
  list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
const join = (items: string[], word: string) =>
  items.length <= 1
    ? (items[0] ?? '')
    : `${items.slice(0, -1).join(', ')} ${word} ${items[items.length - 1]}`;
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;
const windowLabel = (hours: number) =>
  WINDOWS.find(([h]) => h === hours)?.[1] ?? plural(hours, 'hour');

/** The design's menu: an in-flow panel of check rows under its button. */
const Menu: FC<{ groups: Group[] }> = ({ groups }) => (
  <div
    role="menu"
    className="absolute top-[calc(100%+6px)] left-0 z-30 flex max-h-[320px] w-max max-w-[360px] min-w-[200px] flex-col overflow-auto rounded-lg border border-hairline bg-surface-2 p-1 text-left text-label font-normal whitespace-normal no-underline shadow-menu"
  >
    {groups.map((group, i) => (
      <div key={i} className="flex flex-col">
        {group.label && <span className="px-2.5 pt-2 pb-1 text-ink-muted">{group.label}</span>}
        {group.options.map((option) => (
          <div
            key={option.label}
            role="menuitemcheckbox"
            aria-checked={option.on}
            onClick={option.pick}
            className="flex cursor-pointer items-start gap-2.5 rounded-md px-2.5 py-2 text-ink hover:bg-wash"
          >
            <span className="flex h-[18px] w-3.5 flex-none items-center">
              {option.on && <Check className="size-3.5" aria-hidden />}
            </span>
            <span className="min-w-0 text-pretty">{option.label}</span>
          </div>
        ))}
      </div>
    ))}
  </div>
);

const Row: FC<{ label: string; children: ReactNode; first?: boolean }> = ({
  label,
  children,
  first,
}) => (
  <div
    className={cn(
      'grid grid-cols-[112px_minmax(0,1fr)] items-start gap-4 px-6 py-4',
      !first && 'border-t border-hairline'
    )}
  >
    <span className="pt-[5px] text-ink-secondary">{label}</span>
    {children}
  </div>
);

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
      'flex h-8 cursor-pointer items-center gap-1.5 rounded-2xl border text-label',
      on
        ? 'border-ink bg-wash pr-3 pl-[9px] font-medium text-ink'
        : 'border-border-control bg-transparent px-3 font-normal text-ink-secondary'
    )}
  >
    {on && <Check className="size-3.5" strokeWidth={2} aria-hidden />}
    <span>{children}</span>
  </button>
);

const Pill: FC<{ children: ReactNode; onRemove: () => void; name: string }> = ({
  children,
  onRemove,
  name,
}) => (
  <span className="inline-flex h-8 max-w-full items-center gap-1.5 rounded-2xl border border-hairline bg-wash pr-1 pl-3 text-label">
    {children}
    <button
      type="button"
      onClick={onRemove}
      aria-label={`Remove ${name}`}
      className="flex size-6 flex-none cursor-pointer items-center justify-center rounded-xl border-0 bg-transparent p-0 text-ink-secondary hover:bg-surface-1 hover:text-ink"
    >
      <X className="size-3" aria-hidden />
    </button>
  </span>
);

const AddPill: FC<{ label: string; onClick: () => void }> = ({ label, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    className="flex h-8 cursor-pointer items-center gap-1.5 rounded-2xl border border-dashed border-border-control bg-transparent pr-2 pl-3 text-label whitespace-nowrap text-ink-secondary hover:border-ink-secondary hover:text-ink"
  >
    {label}
    <ChevronDown className="size-3.5" aria-hidden />
  </button>
);

const LINK_BUTTON =
  'cursor-pointer self-start border-0 bg-transparent p-0 text-label text-ink-secondary underline decoration-border-control underline-offset-[3px]';

interface Props {
  workspace: string;
  alert: AlertDetailPublic | null;
  choices: AlertChoicesPublic;
  channels: ChannelGroupPublic[];
  /** From an issue's "Alert me about this issue". */
  namedIssue: string | null;
}

/**
 * One alert (designs/screens/Connexity Settings.dc.html, states B6 draft and B7 saved):
 * the back link and the sentence with its parts as menus; the form; Save, Send a test
 * and Cancel; the preview; and for a saved alert what it sent.
 */
export const AlertEditor: FC<Props> = ({ workspace, alert, choices, channels, namedIssue }) => {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [menu, setMenu] = useState<string | null>(null);
  const [when, setWhen] = useState<Event[]>(
    (alert?.when as Event[] | undefined) ?? (namedIssue ? ['spiking'] : ['new', 'reopened'])
  );
  const [calls, setCalls] = useState(String(alert?.spike_calls ?? 5));
  const [share, setShare] = useState(
    alert ? (alert.spike_share == null ? '' : String(alert.spike_share)) : '20'
  );
  const [hours, setHours] = useState(alert?.spike_hours ?? 24);
  const [often, setOften] = useState<Often>((alert?.how_often as Often | undefined) ?? 'day');
  const [severities, setSeverities] = useState<Severity[]>(
    (alert?.severities as Severity[] | undefined) ?? (namedIssue ? [] : ['critical'])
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
  const [status, setStatus] = useState<{
    kind: 'saved' | 'tested' | 'error';
    text: string;
  } | null>(null);
  const [savedAs, setSavedAs] = useState<string | null>(null);

  // Clicking outside any menu closes it (the design's [data-almenu]).
  useEffect(() => {
    if (!menu) return;
    const close = (event: MouseEvent) => {
      if (!(event.target as Element).closest('[data-almenu]')) setMenu(null);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [menu]);

  const open = (key: string) => () => setMenu((m) => (m === key ? null : key));
  const edit =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      set(value);
      setStatus(null);
    };

  const agentName = (id: string) => choices.agents.find((a) => a.id === id)?.name ?? 'an agent';
  const kindName = (id: string) => choices.kinds.find((k) => k.id === id)?.name ?? id;
  const issueName = (id: string) => choices.issues.find((i) => i.id === id)?.name ?? 'an issue';
  const channelOf = (key: string) => {
    const [connectionId = '', channelId = ''] = key.split('/');
    const group = channels.find((g) => g.connection_id === connectionId);
    const known = alert?.where.find(
      (w) => w.connection_id === connectionId && w.channel_id === channelId
    );
    const found = group?.channels.find((c) => c.id === channelId);
    return {
      connectionId,
      channelId,
      name: found?.name ?? known?.channel_name ?? channelId,
      slack: group?.name ?? known?.connection_name ?? 'Slack',
      // Gone from Slack: not among its channels any more, while Slack answers.
      gone: !!group && !group.error && !found,
    };
  };

  const body: AlertWrite = useMemo(() => {
    const named_ = named;
    return {
      alert_id: alert?.id ?? null,
      when,
      spike_calls: Number(calls) || 1,
      ...(share === ''
        ? { no_spike_share: true }
        : { spike_share: Math.min(Number(share) || 1, 100) }),
      spike_hours: hours,
      how_often: often,
      severities: named_ ? [] : severities,
      agent_ids: named_ ? [] : agents,
      kinds: named_ ? [] : kinds,
      issue_ids: named_ ? issues : [],
      where: where.map((key) => {
        const [connectionId = '', channelId = ''] = key.split('/');
        const group = channels.find((g) => g.connection_id === connectionId);
        const name =
          group?.channels.find((c) => c.id === channelId)?.name ??
          alert?.where.find((w) => w.connection_id === connectionId && w.channel_id === channelId)
            ?.channel_name ??
          null;
        // The name is trusted for the preview only; saving names it from Slack.
        return { connection_id: connectionId, channel_id: channelId, channel_name: name };
      }),
    };
  }, [
    alert,
    channels,
    when,
    calls,
    share,
    hours,
    often,
    severities,
    agents,
    kinds,
    issues,
    named,
    where,
  ]);
  const snapshot = JSON.stringify(body);
  const [initial] = useState(snapshot);

  // The preview follows the parts, after a short pause in typing. Saves nothing.
  useEffect(() => {
    const timer = setTimeout(async () => {
      const result = await previewAlertAction(body);
      if (result.ok) setPreview(result.preview);
    }, 300);
    return () => clearTimeout(timer);
  }, [body]);

  const spiking = when.includes('spiking');
  const missing = !when.length
    ? 'Choose when it sends.'
    : named && !issues.length
      ? 'Choose at least one issue.'
      : !where.length
        ? 'Choose at least one channel.'
        : spiking && !(Number(calls) >= 1)
          ? 'Enter how many calls make a spike.'
          : null;
  const unchanged = alert != null && (savedAs ?? initial) === snapshot;
  const cantSave = !!missing || unchanged || isPending;

  const save = () => {
    if (cantSave) return;
    startTransition(async () => {
      const result = await saveAlertAction(workspace, alert?.id ?? null, body);
      if (!result.ok) return setStatus({ kind: 'error', text: result.message });
      setSavedAs(snapshot);
      if (!alert) return router.push(UrlGenerator.alert(workspace, result.alert.id));
      setStatus({ kind: 'saved', text: 'Saved' });
      router.refresh();
    });
  };

  const sendTest = () => {
    if (missing) return;
    startTransition(async () => {
      const result = await testDraftAlertAction(body);
      setStatus(
        result.ok
          ? {
              kind: 'tested',
              text: `Test sent to ${join(
                result.channels.map((c) => `#${c}`),
                'and'
              )}`,
            }
          : { kind: 'error', text: result.message }
      );
    });
  };

  const back = () => router.push(UrlGenerator.alerts(workspace));

  // --- The menus ---
  const multi = <T extends string>(
    values: [T, string][],
    chosen: T[],
    set: (v: T[]) => void
  ): Option[] =>
    values.map(([value, label]) => ({
      label,
      on: chosen.includes(value),
      pick: () => edit(set)(toggle(chosen, value)),
    }));
  const sevOptions = multi<Severity>(
    [
      ['critical', 'Critical'],
      ['warning', 'Warning'],
    ],
    severities,
    setSeverities
  );
  const agentOptions = multi(
    choices.agents.map((a) => [a.id, a.name] as [string, string]),
    agents,
    setAgents
  );
  const kindOptions = multi(
    choices.kinds.map((k) => [k.id, k.name] as [string, string]),
    kinds,
    setKinds
  );
  const issueOptions = multi(
    choices.issues.map((i) => [i.id, i.name] as [string, string]),
    issues,
    setIssues
  );
  const whereGroups: Group[] = channels.map((g) => ({
    label: g.name,
    options: multi(
      g.channels.map((c) => [`${g.connection_id}/${c.id}`, `#${c.name}`] as [string, string]),
      where,
      setWhere
    ),
  }));
  const single = <T,>(values: [T, string][], chosen: T, set: (v: T) => void): Option[] =>
    values.map(([value, label]) => ({
      label,
      on: chosen === value,
      pick: () => {
        edit(set)(value);
        setMenu(null);
      },
    }));
  const menus: Record<string, Group[]> = {
    when: [{ options: multi(EVENTS, when, setWhen) }],
    which: named
      ? [{ options: issueOptions }]
      : [
          { label: 'Severity', options: sevOptions },
          { label: 'Kind', options: kindOptions },
        ],
    agents: [{ options: agentOptions }],
    sev: [{ options: sevOptions }],
    kinds: [{ options: kindOptions }],
    issues: [{ options: issueOptions }],
    where: whereGroups,
    often: [
      {
        options: single(
          (['hour', 'day', 'week'] as Often[]).map(
            (v) => [v, `At most once per issue per ${v}`] as [Often, string]
          ),
          often,
          setOften
        ),
      },
    ],
    win: [
      {
        options: single(
          WINDOWS.some(([h]) => h === hours)
            ? WINDOWS
            : [...WINDOWS, [hours, windowLabel(hours)] as [number, string]],
          hours,
          setHours
        ),
      },
    ],
  };

  // --- The sentence, worded as the design words it (`parts`) ---
  const which = (() => {
    if (named) {
      const titles = issues.map((i) => `“${issueName(i)}”`);
      return !titles.length
        ? 'a named issue'
        : titles.length > 2
          ? `${titles.length} named issues`
          : join(titles, 'or');
    }
    const level =
      severities.length === 1 ? (severities[0] === 'critical' ? 'Critical' : 'Warning') : '';
    const kind = kinds.length === 1 ? kindName(kinds[0] ?? '') : '';
    const noun = `${kind ? `${kind} ` : ''}issue${kinds.length > 1 ? ` of ${kinds.length} kinds` : ''}`;
    return level || kind ? `a ${level ? `${level} ` : ''}${noun}` : `any ${noun}`;
  })();
  const agentWords = !agents.length
    ? 'any agent'
    : agents.length > 2
      ? `${agents.length} agents`
      : join(agents.map(agentName), 'or');
  const parts: Part[] = [
    [null, 'When '],
    ['which', which],
    [null, ' is '],
    [
      'when',
      join(
        EVENTS.filter(([e]) => when.includes(e)).map(([, l]) => l),
        'or'
      ) || '…',
    ],
    ...(named
      ? []
      : ([
          [null, ' on '],
          ['agents', agentWords],
        ] as Part[])),
    [null, ', tell '],
    [
      'where',
      join(
        where.map((k) => `#${channelOf(k).name}`),
        'and'
      ) || 'a channel',
    ],
    ...(spiking
      ? ([
          [null, ', at most once per issue per '],
          ['often', often],
        ] as Part[])
      : []),
    [null, '.'],
  ];

  // --- The preview ---
  const days = (preview?.by_day ?? []).slice(-30);
  const most = Math.max(1, ...days.map((d) => d.messages));
  const lot =
    preview != null &&
    preview.messages > A_LOT &&
    !named &&
    !(severities.length === 1 && severities[0] === 'critical') &&
    preview.critical_only != null &&
    preview.critical_only < preview.messages;
  const top = (preview?.by_issue ?? []).slice(0, 5);
  const more = (preview?.by_issue.length ?? 0) - top.length;

  const filterButton = (key: string, name: string, value: string, set: boolean) => (
    <div key={key} data-almenu="1" className="relative">
      <button
        type="button"
        onClick={open(key)}
        className={cn(
          'flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border pr-2 pl-2.5 text-label text-ink',
          set ? 'border-ink-secondary bg-wash' : 'border-border-control bg-transparent'
        )}
      >
        <span className="text-ink-secondary">{name}</span>
        <span>{value}</span>
        <ChevronDown className="size-3.5 flex-none text-ink-secondary" aria-hidden />
      </button>
      {menu === key && <Menu groups={menus[key] ?? []} />}
    </div>
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <button
          type="button"
          onClick={back}
          className="-ml-1 flex h-7 cursor-pointer items-center gap-1 self-start rounded-md border-0 bg-transparent pr-2 pl-1 text-label text-ink-secondary hover:bg-wash hover:text-ink"
        >
          <ChevronLeft className="size-4" aria-hidden />
          Alerts
        </button>
        <div
          role="heading"
          aria-level={2}
          className="text-[20px] leading-8 text-pretty text-ink-secondary"
        >
          {parts.map(([key, text], i) =>
            key ? (
              <span key={i} data-almenu="1" className="relative">
                <button
                  type="button"
                  aria-haspopup="menu"
                  onClick={open(`s:${key}`)}
                  className="inline cursor-pointer border-0 bg-transparent p-0 text-left font-medium text-ink underline decoration-border-control decoration-1 underline-offset-[6px] hover:decoration-ink"
                >
                  {text}
                </button>
                {menu === `s:${key}` && <Menu groups={menus[key] ?? []} />}
              </span>
            ) : (
              <span key={i}>{text}</span>
            )
          )}
        </div>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)_320px] items-start gap-4">
        <div className="flex min-w-0 flex-col gap-4">
          <div className="rounded-xl border border-hairline bg-surface-1">
            <Row label="When" first>
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap gap-2">
                  {EVENTS.map(([value, label]) => (
                    <Chip
                      key={value}
                      on={when.includes(value)}
                      onClick={() => edit(setWhen)(toggle(when, value))}
                    >
                      {label}
                    </Chip>
                  ))}
                </div>
                {spiking && (
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-label text-ink-secondary">
                    <span>at least</span>
                    <input
                      value={calls}
                      onChange={(e) =>
                        edit(setCalls)(e.target.value.replace(DIGITS, '').slice(0, 4))
                      }
                      inputMode="numeric"
                      aria-label="Calls"
                      className="h-8 w-[52px] rounded-lg border border-border-control bg-surface-0 px-2 text-center text-label font-medium text-ink outline-none"
                    />
                    <span>calls and</span>
                    <span className="inline-flex items-center gap-1">
                      <input
                        value={share}
                        onChange={(e) =>
                          edit(setShare)(e.target.value.replace(DIGITS, '').slice(0, 3))
                        }
                        inputMode="numeric"
                        placeholder="any"
                        aria-label="Share of the agent’s calls, in percent"
                        className="h-8 w-[52px] rounded-lg border border-border-control bg-surface-0 px-2 text-center text-label font-medium text-ink outline-none"
                      />
                      <span>%</span>
                    </span>
                    <span>of the agent’s calls in</span>
                    <div data-almenu="1" className="relative">
                      <button
                        type="button"
                        onClick={open('win')}
                        className="flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-border-control bg-transparent pr-2 pl-2.5 text-label font-medium whitespace-nowrap text-ink"
                      >
                        {windowLabel(hours)}
                        <ChevronDown className="size-3.5 text-ink-secondary" aria-hidden />
                      </button>
                      {menu === 'win' && <Menu groups={menus.win ?? []} />}
                    </div>
                  </div>
                )}
              </div>
            </Row>

            <Row label="Which issues">
              <div className="flex min-w-0 flex-col gap-2.5">
                {named ? (
                  <>
                    <div className="flex flex-wrap gap-2">
                      {issues.map((id) => (
                        <Pill
                          key={id}
                          name={issueName(id)}
                          onRemove={() => edit(setIssues)(issues.filter((i) => i !== id))}
                        >
                          <span className="min-w-0 truncate">{issueName(id)}</span>
                        </Pill>
                      ))}
                      <div data-almenu="1" className="relative">
                        <AddPill label="Add issue" onClick={open('issues')} />
                        {menu === 'issues' && <Menu groups={menus.issues ?? []} />}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => edit(setNamed)(false)}
                      className={LINK_BUTTON}
                    >
                      Use severity, agents and kind instead
                    </button>
                  </>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-2">
                      {filterButton(
                        'sev',
                        'Severity',
                        !severities.length
                          ? 'Any'
                          : severities.length === 2
                            ? 'Critical, Warning'
                            : severities[0] === 'critical'
                              ? 'Critical'
                              : 'Warning',
                        severities.length > 0
                      )}
                      {filterButton(
                        'agents',
                        'Agents',
                        !agents.length
                          ? 'Any'
                          : agents.length === 1
                            ? agentName(agents[0] ?? '')
                            : `${agents.length} agents`,
                        agents.length > 0
                      )}
                      {filterButton(
                        'kinds',
                        'Kind',
                        !kinds.length
                          ? 'Any'
                          : kinds.length === 1
                            ? kindName(kinds[0] ?? '')
                            : `${kinds.length} kinds`,
                        kinds.length > 0
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => edit(setNamed)(true)}
                      className={LINK_BUTTON}
                    >
                      Choose named issues instead
                    </button>
                  </>
                )}
              </div>
            </Row>

            <Row label="Where">
              <div className="flex min-w-0 flex-wrap gap-2">
                {where.map((key) => {
                  const c = channelOf(key);
                  return (
                    <Pill
                      key={key}
                      name={`#${c.name}`}
                      onRemove={() => edit(setWhere)(where.filter((w) => w !== key))}
                    >
                      <span>#{c.name}</span>
                      {c.gone ? (
                        <span className="text-warning">Archived in Slack</span>
                      ) : (
                        <span className="text-ink-muted">{c.slack}</span>
                      )}
                    </Pill>
                  );
                })}
                <div data-almenu="1" className="relative">
                  <AddPill label="Add channel" onClick={open('where')} />
                  {menu === 'where' && <Menu groups={whereGroups} />}
                </div>
              </div>
            </Row>

            {spiking && (
              <Row label="How often">
                <div className="flex flex-wrap items-center gap-x-2.5 gap-y-2">
                  <span className="text-label text-ink-secondary">At most once per issue per</span>
                  <div className="flex rounded-lg border border-border-control p-0.5">
                    {(['hour', 'day', 'week'] as Often[]).map((v) => (
                      <button
                        key={v}
                        type="button"
                        onClick={() => edit(setOften)(v)}
                        className={cn(
                          'h-7 cursor-pointer rounded-md border-0 px-3 text-label whitespace-nowrap',
                          often === v
                            ? 'bg-wash font-medium text-ink'
                            : 'bg-transparent font-normal text-ink-secondary'
                        )}
                      >
                        {v}
                      </button>
                    ))}
                  </div>
                </div>
              </Row>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <Button
              type="button"
              disabled={cantSave}
              onClick={save}
              className="rounded-lg disabled:cursor-default disabled:opacity-40"
            >
              Save
            </Button>
            <button
              type="button"
              disabled={isPending}
              onClick={sendTest}
              className="h-9 flex-none cursor-pointer rounded-lg border border-border-control bg-transparent px-3.5 text-body text-ink hover:bg-wash"
            >
              Send a test
            </button>
            <button
              type="button"
              onClick={back}
              className="h-9 flex-none cursor-pointer rounded-lg border-0 bg-transparent px-3 text-body text-ink-secondary hover:bg-wash hover:text-ink"
            >
              Cancel
            </button>
            {status?.kind === 'saved' && (
              <span role="status" className="text-label text-ink-secondary">
                Saved
              </span>
            )}
            {status?.kind === 'tested' && (
              <span role="status" className="flex items-center gap-1.5 text-label text-passed">
                <Check className="size-3.5" aria-hidden />
                {status.text}
              </span>
            )}
            {status?.kind === 'error' && (
              <span role="alert" className="text-label text-critical">
                {status.text}
              </span>
            )}
            {!status && missing && <span className="text-label text-ink-muted">{missing}</span>}
          </div>
        </div>

        <div className="flex flex-col gap-3.5 rounded-xl border border-hairline bg-surface-1 px-6 py-5">
          <h2 className="m-0 text-body font-medium">Preview</h2>
          <p className="m-0 text-pretty">
            {preview == null
              ? ' '
              : preview.messages
                ? `In the last 30 days this alert would have sent ${plural(preview.messages, 'message')} about ${plural(preview.issues, 'issue')}.`
                : 'In the last 30 days this alert would have sent nothing.'}
          </p>
          <div className="flex flex-col gap-1.5">
            <div className="grid h-12 grid-cols-[repeat(30,minmax(0,1fr))] items-end gap-0.5 border-b border-hairline">
              {days.map((d, i) => {
                const ago = days.length - 1 - i;
                return (
                  <div
                    key={d.day}
                    title={`${ago === 0 ? 'Today' : `${ago} day${ago === 1 ? '' : 's'} ago`}: ${plural(d.messages, 'message')}`}
                    className="rounded-t-[2px] bg-ink-secondary"
                    style={{
                      height: `${(d.messages / most) * 100}%`,
                      minHeight: d.messages ? 2 : 0,
                    }}
                  />
                );
              })}
            </div>
            <div className="flex justify-between text-label text-ink-muted">
              <span>30 days ago</span>
              <span>Today</span>
            </div>
          </div>
          {lot && (
            <p className="m-0 text-label text-pretty text-ink-secondary">
              That’s a lot.{' '}
              <button
                type="button"
                onClick={() => edit(setSeverities)(['critical'])}
                className="cursor-pointer border-0 bg-transparent p-0 text-label text-ink underline decoration-border-control underline-offset-[3px]"
              >
                Critical only
              </button>{' '}
              would be {preview.critical_only}.
            </p>
          )}
          {top.length > 0 && (
            <div className="flex flex-col">
              {top.map((i) => (
                <div
                  key={i.issue_id}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-3 border-t border-hairline py-1.5 text-label"
                >
                  <span title={i.title} className="truncate">
                    {i.title}
                  </span>
                  <span className="text-ink-secondary">{i.messages}</span>
                </div>
              ))}
              {more > 0 && (
                <span className="border-t border-hairline pt-1.5 text-label text-ink-muted">
                  {plural(more, 'more issue')}
                </span>
              )}
            </div>
          )}
          <p className="m-0 text-label text-pretty text-ink-muted">
            An estimate: past calls counted as if they had just happened.
          </p>
        </div>
      </div>

      {alert && (
        <div className="overflow-hidden rounded-xl border border-hairline bg-surface-1">
          <div className="flex items-baseline gap-3 px-6 pt-5 pb-3">
            <h2 className="m-0 text-body font-medium">What it sent</h2>
            <span className="text-label text-ink-muted">Latest first</span>
          </div>
          {alert.sent.length > 0 ? (
            <>
              <div className="grid h-10 grid-cols-[128px_80px_minmax(0,1fr)_128px_200px] items-center gap-4 border-t border-hairline px-6 text-label text-ink-secondary">
                <span>Time</span>
                <span>Event</span>
                <span>Issue</span>
                <span>Channel</span>
                <span>Result</span>
              </div>
              {alert.sent.map((n, i) => {
                const text = n.label ?? n.issue ?? 'an issue';
                const href = n.issue_id
                  ? UrlGenerator.issue(workspace, n.issue_id)
                  : UrlGenerator.issues(workspace);
                return (
                  <div
                    key={i}
                    className="grid min-h-11 grid-cols-[128px_80px_minmax(0,1fr)_128px_200px] items-center gap-4 border-t border-hairline px-6 py-2"
                  >
                    <span suppressHydrationWarning className="whitespace-nowrap">
                      {sentAt(n.at)}
                    </span>
                    <span className="text-ink-secondary">
                      {n.event === 'burst' ? 'Many' : (EVENT_LABEL[n.event] ?? n.event)}
                    </span>
                    <Link
                      href={href}
                      title={text}
                      className="min-w-0 truncate text-ink no-underline hover:underline"
                    >
                      {text}
                    </Link>
                    <span className="text-ink-secondary">#{n.channel}</span>
                    {n.state === 'sent' ? (
                      <span className="text-ink-secondary">Sent</span>
                    ) : n.state === 'waiting' || n.state === 'held' ? (
                      <span className="text-ink-secondary">Sending</span>
                    ) : (
                      <span className="text-label text-pretty text-critical">
                        Not sent: {n.reason ?? n.state}
                      </span>
                    )}
                  </div>
                );
              })}
            </>
          ) : (
            <div className="border-t border-hairline px-6 pt-3.5 pb-[18px] text-ink-secondary">
              Nothing sent yet.
            </div>
          )}
        </div>
      )}
    </div>
  );
};
