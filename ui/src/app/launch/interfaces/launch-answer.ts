import { BeforeStart } from './before-start';
import { EngineDraft } from './engine-draft';
import { LaunchJob } from './launch-job';
import { LaunchRecent } from './launch-recent';
import { LaunchServer } from './launch-server';

/** What GET / POST /api/launch answers. */
export interface LaunchAnswer {
  servers: LaunchServer[];
  job: LaunchJob | null;
  recent: LaunchRecent[];
  /** The program maxedcode started last: a start of another one closes it. */
  ours: { kind: string; label?: string; base?: string } | null;
  /** The program started last. */
  last: string;
  /** The disks were looked through already. */
  searched: boolean;
  /** "Find programs": what was found, by kind. */
  found?: Record<string, unknown>;
  /** A folder with several programs: which one to add (engine inspect). */
  choices?: { label: string; path: string }[];
  engine?: EngineDraft;
  known?: boolean;
  models?: number;
  added?: string;
  /** What a start would meet (do: before). */
  before?: BeforeStart;
  error?: string;
}
