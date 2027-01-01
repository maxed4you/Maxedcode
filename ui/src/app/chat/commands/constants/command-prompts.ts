/** What /run sends without words of its own: leave Plan and do what was planned. (For the model: English.) */
export const RUN_PROMPT = 'Continue: implement what you planned in the plan. No new plan.';

/** What /init sends: write the project's instruction file for an agent. (For the model: English.) */
export const INIT_PROMPT =
  'Look at the project in the current folder: its folder tree, README, config and test files. Write its instruction' +
  ' file for an agent: how to run and test this project, what lives in which folder, the conventions and what to ' +
  'avoid. If AGENTS.md or CLAUDE.md is there, improve that one and do not add a second: edit it in place, keep ' +
  'every rule a person wrote in it, word for word. If neither is there, create CLAUDE.md. New text: up to 120 lines' +
  ' of plain markdown, facts only, nothing you did not read, and nothing one look at the file tree tells.';
