/**
 * Copy text that is still being fetched. A clipboard write must start inside the click,
 * and the text comes from the server, so the write is given a promise of it (Safari
 * refuses a write that starts after an await). Falls back to a plain write.
 */
export const copyFetched = async (fetchText: () => Promise<string | null>): Promise<boolean> => {
  const text = fetchText();
  try {
    if (typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
      const blob = text.then((value) => {
        if (value === null) throw new Error('No text to copy');
        return new Blob([value], { type: 'text/plain' });
      });
      await navigator.clipboard.write([new ClipboardItem({ 'text/plain': blob })]);
      return true;
    }
    const value = await text;
    if (value === null) return false;
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    return false;
  }
};
