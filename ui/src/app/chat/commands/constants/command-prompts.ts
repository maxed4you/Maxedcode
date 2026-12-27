/** What /run sends without words of its own: leave Plan and do what was planned. (For the model: English.) */
export const RUN_PROMPT = 'Continue: implement what you planned in the plan. No new plan.';

/** What /init sends: write the project's instruction file for an agent. (For the model: English.) */
export const INIT_PROMPT =
  'Look at the project in the current folder: its folder tree, README, config and test files. Write (or improve, ' +
  'if it exists) its instruction file for an agent, CLAUDE.md or AGENTS.md: how to run and test this project, what lives in ' +
  'which folder, the conventions and what to avoid. Up to 120 lines of plain markdown, facts only, nothing you did not read.';
