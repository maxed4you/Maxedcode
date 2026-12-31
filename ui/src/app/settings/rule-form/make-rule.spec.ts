import { makeRule, readRule } from './make-rule';

/** Whether a rule fits a command, as permissions.match does it. */
function fits(rule: string, command: string): boolean {
  return new RegExp(rule.slice(rule.indexOf('(') + 1, -1), 'i').test(command);
}

describe('makeRule', () => {
  it('is the tool alone when no command is named', () => {
    expect(makeRule('allow', 'write')).toBe('write');
  });

  it('allows that command with anything after it, but no second command behind it', () => {
    const rule = makeRule('allow', 'powershell', 'git status');
    for (const command of ['git status', 'git  status -s', ' git status --short src']) expect(fits(rule, command)).toBe(true);
    for (const command of ['git statusx', 'git push', 'git status; rm -r x', 'git status && del x', 'git status > a.txt', 'echo git status', 'git status\nrm x', 'git status $(rm x)']) {
      expect(fits(rule, command)).toBe(false);
    }
  });

  it('asks about it or forbids it wherever it stands', () => {
    const rule = makeRule('deny', 'powershell', 'git push');
    for (const command of ['git push', 'cd x; git push origin', 'a && git  push']) expect(fits(rule, command)).toBe(true);
    expect(fits(rule, 'git pushx')).toBe(false);
  });

  it('takes the special signs of a command as they are', () => {
    expect(fits(makeRule('allow', 'powershell', 'python -m pytest tests/a.py'), 'python -m pytest tests/a.py -q')).toBe(true);
    expect(fits(makeRule('allow', 'powershell', 'a.b'), 'axb')).toBe(false);
  });

  it('reads its own rules back as people do, and others without their escapes', () => {
    expect(readRule(makeRule('allow', 'powershell', 'git status'))).toBe('powershell: git status …');
    expect(readRule(makeRule('ask', 'powershell', 'npm run a.b'))).toBe('powershell: npm run a.b …');
    expect(readRule('powershell(^python\\ \\-m\\ pytest$)')).toBe('powershell(^python -m pytest$)');
    expect(readRule('py_run')).toBe('py_run');
  });
});
