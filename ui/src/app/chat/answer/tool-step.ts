import { computed, signal } from '@angular/core';
import { EDIT_TOOLS } from './constants/edit-tools';
import { HelperLog } from './helper-log';
import { DiffLine } from './interfaces/diff-line';
import { ToolArgs } from './interfaces/tool-args';
import { ToolCall } from './interfaces/tool-call';
import { changeCount, editLines, exitCode, parseArgs, stepFailed, withoutAnsi } from './step-info';

/** Helpers whose own steps show as a timeline under their step. */
const HELPERS = new Set(['browser', 'subagent']);

/**
 * One tool call of the model and what came of it: running (with a clock), then done (its result), failed (the
 * result says so), or left unfinished when the turn ended. The step's view draws it.
 */
export class ToolStep {
  readonly id: string;
  readonly name: string;
  readonly args: ToolArgs;
  /** The lines this call changes in a file (an edit tool with a path), else null. */
  readonly edit: DiffLine[] | null;
  readonly helperLog: HelperLog | null;

  /** When it started (ms since 1970), for the clock of a running step; null for a step of a saved chat. */
  readonly startedAt: number | null;
  readonly done = signal(false);
  /** The turn ended before the step's result came. */
  readonly unfinished = signal(false);
  readonly result = signal('');
  readonly milliseconds = signal(0);
  /** The helper's latest line, shown under its step while it works. */
  readonly childLine = signal('');

  readonly failed = computed(() => this.done() && stepFailed(this.result()));
  readonly exitCode = computed(() => (this.done() ? exitCode(this.result()) : null));
  readonly changes = computed(() => (this.edit ? changeCount(this.edit) : null));
  /** maxedcode did not run it because nobody could confirm it: the view offers what to do. */
  readonly notRun = computed(() => this.done() && /^\s*Error: NOT run/.test(this.result()));

  constructor(call: ToolCall, startedAt: number | null) {
    this.id = call.id;
    this.name = call.name;
    this.args = parseArgs(call.args);
    this.startedAt = startedAt;
    this.edit = EDIT_TOOLS.has(call.name) && typeof this.args['path'] === 'string' ? editLines(call.name, this.args) : null;
    this.helperLog = HELPERS.has(call.name) ? new HelperLog() : null;
  }

  /** The step's file, for an edit. */
  get path(): string {
    return typeof this.args['path'] === 'string' ? this.args['path'] : '';
  }

  /** Its result came (colour codes of a terminal taken out). Only the first result counts. */
  finish(content: string, milliseconds = 0): void {
    if (this.done()) return;
    this.result.set(withoutAnsi(content));
    this.milliseconds.set(milliseconds || (this.startedAt ? Date.now() - this.startedAt : 0));
    this.done.set(true);
  }

  /** The turn ended (or was stopped) before its result. */
  leaveUnfinished(): void {
    if (!this.done()) this.unfinished.set(true);
  }
}
