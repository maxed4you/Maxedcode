import { Component, inject } from '@angular/core';
import { ChatSessions } from '../../chat/session/chat-sessions';
import { OpenChats } from '../../chat/session/open-chats';
import { Chats } from '../../chats/chats';
import { ChatSummary } from '../../chats/interfaces/chat-summary';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Toasts } from '../../shared/toast/toasts';

/** The open temporary chats, above the projects: a click opens one, its cross closes it for good. Nothing when there is none. */
@Component({
  selector: 'mx-ghost-list',
  imports: [Icon, LanguagePipe],
  templateUrl: './ghost-list.html',
  styleUrl: './ghost-list.scss',
})
export class GhostList {
  private readonly chatSessions = inject(ChatSessions);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  protected readonly chats = inject(Chats);
  protected readonly openChats = inject(OpenChats);

  protected openChat(chat: ChatSummary): void {
    void this.chatSessions.open(chat);
  }

  protected closeChat(chat: ChatSummary): void {
    this.chatSessions
      .remove(chat)
      .catch((error) => this.toasts.show(this.language.text('opFailed') + ': ' + String((error as Error).message ?? error)));
  }
}
