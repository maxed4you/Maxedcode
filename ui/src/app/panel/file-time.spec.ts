import { fileTime } from './file-time';

describe('fileTime', () => {
  const now = new Date(2026, 11, 27, 18, 0);

  it('shows the time for today', () => {
    expect(fileTime(new Date(2026, 11, 27, 9, 5).getTime() / 1000, 'en', now)).toBe('09:05');
  });

  it('shows the day for another day, and the year for another year', () => {
    expect(fileTime(new Date(2026, 2, 12).getTime() / 1000, 'en', now)).toBe('12 Mar');
    expect(fileTime(new Date(2025, 2, 12).getTime() / 1000, 'en', now)).toBe('12 Mar 2025');
  });

  it('shows nothing without a time', () => {
    expect(fileTime(0, 'en', now)).toBe('');
  });
});
