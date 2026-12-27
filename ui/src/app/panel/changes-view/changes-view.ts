import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { DiffLine } from '../../chat/answer/interfaces/diff-line';
import { OpenChats } from '../../chat/session/open-chats';
import { Turns } from '../../chat/session/turns';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { chatChanges } from '../chat-changes';
import { ReviewNote } from '../interfaces/review-note';
import { Panel } from '../panel';

/** The longest part of an edit shown. */
const MOST_LINES = 600;

/**
 * Everything the chat's edits changed, file by file. The user can write a note on any changed line (the + at its
 * end) and send the notes to the agent in one message.
 */
@Component({
  selector: 'mx-changes-view',
  imports: [Icon, LanguagePipe],
  templateUrl: './changes-view.html',
  styleUrl: './changes-view.scss',
})
export class ChangesView {
  protected readonly panel = inject(Panel);
  private readonly openChats = inject(OpenChats);
  private readonly turns = inject(Turns);
  private readonly language = inject(Language);

  protected readonly files = computed(() => chatChanges(this.openChats.current().entries()));
  protected readonly notes = signal<ReviewNote[]>([]);
  /** The line a note is being written on: "<file>:<edit>:<line>". */
  protected readonly writingAt = signal('');
  protected readonly mostLines = MOST_LINES;

  constructor() {
    // another chat: its own changes, no notes yet
    effect(() => {
      this.openChats.current();
      untracked(() => {
        this.notes.set([]);
        this.writingAt.set('');
      });
    });
  }

  protected lineClass(line: DiffLine): string {
    return line[0] === '+' ? 'added' : line[0] === '-' ? 'removed' : line[0] === '@' ? 'gap' : '';
  }

  protected notesOn(path: string, line: string): ReviewNote[] {
    return this.notes().filter((note) => note.path === path && note.line === line);
  }

  protected addNote(path: string, line: string, field: HTMLTextAreaElement): void {
    const text = field.value.trim();
    if (!text) return;
    this.notes.update((notes) => [...notes, { path, line, text }]);
    this.writingAt.set('');
  }

  /** One message with every note, as a list the agent can work through. */
  protected sendNotes(): void {
    const notes = this.notes();
    if (!notes.length) return;
    const list = notes.map((note) => `- ${note.path}: «${note.line.trim().slice(0, 120)}» — ${note.text}`);
    const text = this.language.text('notesIntro') + '\n' + list.join('\n');
    const session = this.openChats.current();
    if (session.running()) this.turns.deliver(session, { text });
    else this.turns.run(session, text);
    this.notes.set([]);
  }
}
