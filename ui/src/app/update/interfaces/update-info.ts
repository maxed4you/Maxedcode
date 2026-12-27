/** What GET /api/update answers (agent/maxedcode/update.py status()). */
export interface UpdateInfo {
  version: string;
  /** The latest version seen on npm / GitHub. */
  latest: string;
  /** A newer version downloaded and ready to install ('' when none). */
  ready: string;
  newer: boolean;
  /** This copy is an install (a git working copy is never updated). */
  installed: boolean;
  /** Updates install at the next start by themselves. */
  auto: boolean;
  error: string;
  /** The version just installed, said once after an update. */
  notice?: string;
  boot?: string;
}
