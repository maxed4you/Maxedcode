import { ChosenStart } from './interfaces/chosen-start';
import { LaunchPick } from './interfaces/launch-pick';
import { LaunchServer } from './interfaces/launch-server';

const USUAL_CONTEXT = 32768;

/**
 * How a program would start: the way chosen on the page, else the one started last, else what the user set up
 * themselves (an own way, a script found on the disks), else the program's own start; the model chosen, else the
 * loaded one, else the one started last, else the first.
 */
export function pickOf(server: LaunchServer, pick: LaunchPick | undefined): ChosenStart {
  const chosen = pick ?? {};
  const ways = server.ways ?? [];
  const has = (id: string | undefined) => !!id && ways.some((way) => way.id === id);
  const bySource = (source: string) => ways.find((way) => way.source === source)?.id;
  const way =
    (has(chosen.way) ? chosen.way : has(server.last_way) ? server.last_way : '') ||
    bySource('own') ||
    (server.engine ? bySource('builtin') || bySource('engine') : bySource('found')) ||
    bySource('builtin') ||
    '';
  const models = server.models ?? [];
  const model =
    models.find((m) => m.id === chosen.model) ??
    models.find((m) => m.loaded) ??
    models.find((m) => m.id === server.last_model) ??
    models[0] ??
    null;
  const ctx = chosen.ctx || (model?.loaded && server.loaded?.ctx) || model?.pick_ctx || USUAL_CONTEXT;
  return { way, wayObject: ways.find((w) => w.id === way) ?? null, model, ctx, opts: chosen.opts ?? { ...server.opts } };
}
