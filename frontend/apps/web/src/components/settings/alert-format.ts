/** Times as the alerts design writes them (designs/screens/Connexity Settings.dc.html). */

const pad = (n: number) => String(n).padStart(2, '0');
const clock = (at: Date) => `${pad(at.getHours())}:${pad(at.getMinutes())}`;
const monthDay = (at: Date) => at.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

/** "2 hours ago", "today 11:02", "Nov 21": after "Last sent". */
export const lastSent = (iso: string) => {
  const at = new Date(iso);
  const now = new Date();
  const minutes = Math.round((now.getTime() - at.getTime()) / 60_000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'} ago`;
  if (minutes < 6 * 60) {
    const hours = Math.round(minutes / 60);
    return `${hours} hour${hours === 1 ? '' : 's'} ago`;
  }
  if (sameDay(at, now)) return `today ${clock(at)}`;
  return monthDay(at);
};

/** "Today 11:02", "Yesterday 16:05", "Nov 30 10:12": the "What it sent" time column. */
export const sentAt = (iso: string) => {
  const at = new Date(iso);
  const now = new Date();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(at, now)) return `Today ${clock(at)}`;
  if (sameDay(at, yesterday)) return `Yesterday ${clock(at)}`;
  return `${monthDay(at)} ${clock(at)}`;
};

/** "Until Dec 9": a mute's end, from today. */
export const untilDay = (days: number) => {
  const at = new Date();
  at.setDate(at.getDate() + days);
  return monthDay(at);
};

export const monthDayOf = (iso: string) => monthDay(new Date(iso));
