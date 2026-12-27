import { Component, computed, inject, input, output, signal } from '@angular/core';
import { ChatSummary } from '../chats/interfaces/chat-summary';
import { ChatSessions } from '../chat/session/chat-sessions';
import { Chats } from '../chats/chats';
import { timeAgo } from '../chats/time-ago';
import { Language } from '../language/language';
import { LanguagePipe } from '../language/language-pipe';
import { Icon } from '../shared/icon/icon';
import { InlineRename } from '../shared/inline-rename/inline-rename';
import { Toasts } from '../shared/toast/toasts';

/**
 * One chat in the sidebar: a spinner while its turn runs, a dot when it finished unseen, its name and age, and
 * buttons to move, rename, archive or delete it. It can be dragged onto a folder of its project.
 */
@Component({
  selector: 'mx-chat-row',
  imports: [Icon, InlineRename, LanguagePipe],
  templateUrl: './chat-row.html',
  styleUrl: './chat-row.scss',
})
export class ChatRow {
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  readonly chat = input.required<ChatSummary>();
  /** Inside one of the project's folders: drawn indented. */
  readonly nested = input(false);
  /** The "move to a folder" button was pressed: the list opens its menu at the button. */
  readonly moveAsked = output<HTMLElement>();

  protected readonly renaming = signal(false);
  protected readonly dragging = signal(false);
  protected readonly isOpen = computed(() => this.chats.openId() === this.chat().id);
  protected readonly unseen = computed(() => !!this.chats.unseen()[this.chat().id]);
  protected readonly age = computed(() => timeAgo(this.chat().ts, this.language));

  protected openChat(): void {
    this.chatSessions.open(this.chat());
  }

  protected startDrag(event: DragEvent): void {
    this.dragging.set(true);
    event.dataTransfer?.setData('text/x-chat', this.chat().id);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  }

  protected saveName(title: string): void {
    this.chats.rename(this.chat(), title).catch((error) => this.failed(error));
  }

  protected toggleArchived(): void {
    const archived = !this.chat().archived;
    this.chats
      .archive(this.chat(), archived)
      .then(() => this.toasts.show(this.language.text(archived ? 'archived' : 'unarchive')))
      .catch((error) => this.failed(error));
  }

  protected deleteChat(): void {
    const question = this.language.text(this.chat().running ? 'deleteRunAsk' : 'deleteAsk');
    if (!confirm(question)) return;
    this.chats.remove(this.chat()).catch((error) => this.failed(error));
  }

  private failed(error: unknown): void {
    this.toasts.show(this.language.text('opFailed') + ': ' + String((error as Error).message ?? error));
  }
}
