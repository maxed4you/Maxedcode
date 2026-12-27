import { ChatEntry } from '../chat/session/interfaces/chat-entry';
import { ChangedFileEdits } from './interfaces/changed-file-edits';

/** Every file the chat's edits changed, in the order they were first changed (an edit that failed changed nothing). */
export function chatChanges(entries: ChatEntry[]): ChangedFileEdits[] {
  const byPath = new Map<string, ChangedFileEdits>();
  for (const entry of entries) {
    if (entry.kind !== 'answer') continue;
    for (const item of entry.answer.work()) {
      if (item.kind !== 'tool') continue;
      const step = item.step;
      if (!step.edit || !step.done() || step.failed()) continue;
      const key = step.path.toLowerCase();
      const file = byPath.get(key) ?? { path: step.path, edits: [], added: 0, removed: 0 };
      file.edits.push(step.edit);
      file.added += step.edit.filter(([sign]) => sign === '+').length;
      file.removed += step.edit.filter(([sign]) => sign === '-').length;
      byPath.set(key, file);
    }
  }
  return [...byPath.values()];
}
