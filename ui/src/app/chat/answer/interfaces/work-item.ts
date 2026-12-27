import { WritableSignal } from '@angular/core';
import { ToolStep } from '../tool-step';

/** One item of an answer's work list. */
export type WorkItem =
  | { kind: 'reasoning'; text: WritableSignal<string> }
  /** Text the model wrote before tool calls: part of its work, not its answer. */
  | { kind: 'reply'; text: string }
  /** A note of the run (the reply hit the length limit and goes on ...): a texts.csv key, or a text when unknown. */
  | { kind: 'notice'; textKey: string | null; text: string }
  | { kind: 'tool'; step: ToolStep };
