import { LaunchServer } from './interfaces/launch-server';

/** The ways of a program are shown as a list when there is a choice: more than its own start, or for "other". */
export function waysListed(server: LaunchServer): boolean {
  const ways = server.ways ?? [];
  return ways.length > 1 || (ways.length > 0 && ways[0].type !== 'builtin') || server.kind === 'other';
}
