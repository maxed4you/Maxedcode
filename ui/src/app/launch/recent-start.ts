import { shortModelName } from '../agent-settings/model-names';
import { LaunchRecent } from './interfaces/launch-recent';
import { LaunchServer } from './interfaces/launch-server';
import { StartRequest } from './interfaces/start-request';

/** The same start again: one of the last ones, with the program's settings as they are now. */
export function recentStart(recent: LaunchRecent, servers: LaunchServer[]): StartRequest {
  const server = servers.find((s) => s.kind === recent.kind);
  return {
    kind: recent.kind,
    label: recent.label,
    name: recent.model ? shortModelName(recent.model) : recent.name || recent.label,
    way: recent.way,
    model: recent.model,
    ctx: recent.ctx,
    opts: recent.model && server ? server.opts : null,
  };
}
