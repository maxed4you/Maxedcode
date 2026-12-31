import { isTabKey } from './tab-keys';

describe('isTabKey', () => {
  it('takes Ctrl+Tab and Ctrl+Alt+W, and leaves the shell its own keys', () => {
    const key = (code: string, ctrlKey: boolean, altKey = false) => isTabKey({ code, ctrlKey, altKey });
    expect(key('Tab', true)).toBe(true);
    expect(key('KeyW', true, true)).toBe(true);
    expect(key('Tab', false)).toBe(false);
    expect(key('KeyW', true)).toBe(false);
  });
});
