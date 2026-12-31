import { Component, inject, signal } from '@angular/core';
import { Composer } from '../../composer/composer/composer';
import { OpenChats } from '../../session/open-chats';
import { SideDock } from '../../side-questions/side-dock/side-dock';
import { ChatHeader } from '../chat-header/chat-header';
import { ChatLog } from '../chat-log/chat-log';
import { StartScreen } from '../start-screen/start-screen';
import { QuoteButton } from '../quote-button/quote-button';

/**
 * The open chat in the middle of the window: its head, its messages (or the trace view), and the input under them.
 * A chat with nothing yet shows the start screen over the input instead.
 */
@Component({
  selector: 'mx-chat-view',
  imports: [ChatHeader, ChatLog, Composer, QuoteButton, SideDock, StartScreen],
  templateUrl: './chat-view.html',
  styleUrl: './chat-view.scss',
})
export class ChatView {
  protected readonly openChats = inject(OpenChats);
  protected readonly view = signal<'chat' | 'trace'>('chat');
}
