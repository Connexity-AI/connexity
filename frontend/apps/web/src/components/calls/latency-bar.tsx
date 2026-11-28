'use client';

import { useState } from 'react';

import { cn } from '@workspace/ui/lib/utils';

import type { LatencyPartPublic } from '@/client/types.gen';
import type { FC } from 'react';

/** The parts of a wait, each with its colour, the same everywhere (design 28). */
const KINDS: Record<LatencyPartPublic['kind'], { name: string; colour: string }> = {
  speech_to_text: { name: 'Speech to text', colour: 'bg-lat-stt' },
  model: { name: 'Model', colour: 'bg-lat-model' },
  tool: { name: 'Tool', colour: 'bg-lat-tool' },
  agent_speech: { name: 'Agent speech', colour: 'bg-lat-speech' },
  voice: { name: 'Voice', colour: 'bg-lat-voice' },
  unexplained: { name: 'Unexplained', colour: 'bg-lat-none' },
};

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

const label = (part: LatencyPartPublic) =>
  part.kind === 'tool' ? (part.tool ?? 'Tool') : KINDS[part.kind].name;

/** A wait from the caller stopping to the agent's real answer, part by part in the
 * order they happened, with a marker at the slow line. */
export const LatencyBar: FC<{
  parts: LatencyPartPublic[];
  /** The small version, without labels or ticks. */
  mini?: boolean;
  /** Where the marker sits, in seconds from the caller stopping. */
  thresholdSeconds?: number;
}> = ({ parts, mini = false, thresholdSeconds = 3 }) => {
  const [hover, setHover] = useState<number | null>(null);
  const total = parts.reduce((sum, part) => sum + part.duration_ms, 0);
  if (total <= 0) return null;
  const totalSeconds = total / 1000;
  const step = totalSeconds <= 8 ? 1 : totalSeconds <= 16 ? 2 : 5;
  const ticks: number[] = [];
  for (let t = 0; t <= totalSeconds + 1e-6; t += step) ticks.push(t);
  const shown = hover != null ? parts[hover] : undefined;
  const placed: { part: LatencyPartPublic; left: number; width: number }[] = [];
  for (let i = 0, start = 0; i < parts.length; i += 1) {
    const part = parts[i]!;
    placed.push({ part, left: (start / total) * 100, width: (part.duration_ms / total) * 100 });
    start += part.duration_ms;
  }
  const marker = thresholdSeconds < totalSeconds ? (thresholdSeconds / totalSeconds) * 100 : null;

  return (
    <div
      className={cn('relative w-full tabular-nums', mini ? 'h-2' : 'pt-5')}
      onMouseLeave={() => setHover(null)}
    >
      <div className={cn('relative', mini ? 'h-2' : 'h-7')}>
        <div className={cn('absolute inset-0 overflow-hidden', mini ? 'rounded' : 'rounded-md')}>
          {placed.map(({ part, left, width }, i) => {
            const name = label(part);
            const fits = !mini && width >= Math.max(8, name.length * 1.1);
            return (
              <div
                key={i}
                onMouseEnter={() => setHover(i)}
                className={cn(
                  'absolute top-0 bottom-0 flex items-center overflow-hidden text-label text-lat-ink transition-opacity',
                  KINDS[part.kind].colour,
                  !mini && 'px-[7px]',
                  hover != null && hover !== i && 'opacity-55'
                )}
                style={{
                  left: `${left}%`,
                  width:
                    i === placed.length - 1 ? `${width}%` : `calc(${width}% - ${mini ? 1 : 2}px)`,
                }}
              >
                {fits && (
                  <span className="truncate whitespace-nowrap">
                    {width >= (name.length + 6) * 1.1
                      ? `${name} ${seconds(part.duration_ms)}`
                      : name}
                  </span>
                )}
              </div>
            );
          })}
        </div>
        {marker != null && (
          <div
            className={cn(
              'pointer-events-none absolute z-[2] rounded-[1px] bg-ink',
              mini ? '-top-[3px] -bottom-[3px] w-[1.5px]' : '-top-1 -bottom-1 w-0.5'
            )}
            style={{ left: `calc(${marker}% - 1px)` }}
          >
            {!mini && (
              <span className="absolute bottom-full left-1/2 -translate-x-1/2 pb-0.5 text-label whitespace-nowrap text-ink-secondary">
                {thresholdSeconds} s
              </span>
            )}
          </div>
        )}
        {shown && (
          <div className="absolute top-full left-0 z-20 mt-1.5 flex flex-col rounded-lg border border-hairline bg-surface-2 px-2.5 py-1.5 text-label shadow-menu">
            <span className="font-medium whitespace-nowrap">
              {label(shown)}
              {shown.kind !== 'tool' && ` · ${seconds(shown.duration_ms)}`}
            </span>
            {shown.kind === 'tool' && (
              <span className="whitespace-nowrap text-ink-secondary">
                Tool · {seconds(shown.duration_ms)} · {shown.tool_status ?? 'ok'}
              </span>
            )}
          </div>
        )}
      </div>
      {!mini && (
        <div className="relative mt-1.5 h-[18px] text-label text-ink-muted">
          {ticks.map((t) => {
            const at = t / totalSeconds;
            return (
              <span
                key={t}
                className="absolute top-0 whitespace-nowrap"
                style={{
                  left: `${at * 100}%`,
                  transform:
                    t === 0 ? 'none' : at > 0.96 ? 'translateX(-100%)' : 'translateX(-50%)',
                }}
              >
                {t} s
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
};
