/** What an allowed command may go on with: anything that does not start another command or write into a file. */
const REST = '(?![\\w-])[^;&|<>`$(){}\\n]*$';

/** Text as a pattern that means just itself; any run of spaces fits a space. */
function literally(text: string): string {
  return text.trim().replace(/[.*+?^${}()|[\]\\/]/g, '\\$&').replace(/\s+/g, '\\s+');
}

/**
 * A rule of permissions.json from what was picked: the tool alone, or the tool and how its command begins. A rule's
 * pattern is a regular expression (agent/maxedcode/tools/permissions.py). To allow, the command must begin so and be only
 * that command ("git status; rm x" is not "git status"); to ask or to forbid, it is enough that it is somewhere in it.
 */
export function makeRule(kind: string, tool: string, command = ''): string {
  if (!command.trim()) return tool;
  const pattern = literally(command);
  return kind === 'allow' ? `${tool}(^\\s*${pattern}${REST})` : `${tool}((?<![\\w-])${pattern}(?![\\w-]))`;
}

/** A rule as people read it: one made here as "powershell: git status …", any other without its escapes. */
export function readRule(rule: string): string {
  const plain = (text: string) => text.replace(/\\s\+/g, ' ').replace(/\\(.)/g, '$1');
  for (const [start, end] of [['(^\\s*', REST + ')'], ['((?<![\\w-])', '(?![\\w-]))']]) {
    const at = rule.indexOf(start);
    if (at > 0 && rule.endsWith(end)) return `${rule.slice(0, at)}: ${plain(rule.slice(at + start.length, -end.length))} …`;
  }
  return plain(rule);
}
