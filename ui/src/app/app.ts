import { Component, OnInit, inject } from '@angular/core';
import { AgentSettings } from './agent-settings/agent-settings';
import { Appearance } from './appearance/appearance';
import { ChatSessions } from './chat/session/chat-sessions';
import { SidePopup } from './chat/side-questions/side-popup/side-popup';
import { ChatView } from './chat/view/chat-view/chat-view';
import { Chats } from './chats/chats';
import { LanguagePipe } from './language/language-pipe';
import { Layout } from './layout/layout';
import { Projects } from './projects/projects';
import { ServerStatus } from './server/server-status';
import { LightboxHost } from './shared/lightbox/lightbox-host';
import { MenuHost } from './shared/menu/menu-host';
import { ToastHost } from './shared/toast/toast-host';
import { Sidebar } from './sidebar/sidebar';

/** The window: the sidebar with projects and chats, the chat in the middle, the panel on the right. */
@Component({
  selector: 'mx-root',
  imports: [ChatView, LanguagePipe, LightboxHost, MenuHost, SidePopup, Sidebar, ToastHost],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  host: {
    '(document:keydown.control.equal)': 'appearance.stepFontSize(1); $event.preventDefault()',
    '(document:keydown.control.minus)': 'appearance.stepFontSize(-1); $event.preventDefault()',
    '(document:keydown.control.alt.keyb)': 'layout.setRail(!layout.rail()); $event.preventDefault()',
  },
})
export class App implements OnInit {
  private readonly projects = inject(Projects);
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly agentSettings = inject(AgentSettings);
  protected readonly status = inject(ServerStatus);
  protected readonly appearance = inject(Appearance);
  protected readonly layout = inject(Layout);

  ngOnInit(): void {
    this.loadProjectsAndChats();
    this.agentSettings.load().catch(() => undefined);
    this.status.start();
  }

  private async loadProjectsAndChats(): Promise<void> {
    await this.projects.load();
    await this.chats.load();
    this.chatSessions.reopenLast();
  }
}
