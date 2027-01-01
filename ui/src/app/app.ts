import { Component, OnInit, inject } from '@angular/core';
import { AgentSettings } from './agent-settings/agent-settings';
import { ModelServerState } from './agent-settings/model-server-state';
import { Appearance } from './appearance/appearance';
import { ChatSessions } from './chat/session/chat-sessions';
import { OpenChats } from './chat/session/open-chats';
import { ChatView } from './chat/view/chat-view/chat-view';
import { Chats } from './chats/chats';
import { Desktop } from './desktop/desktop';
import { Language } from './language/language';
import { LanguagePipe } from './language/language-pipe';
import { Launcher } from './launch/launcher';
import { Layout } from './layout/layout';
import { Projects } from './projects/projects';
import { ServerStatus } from './server/server-status';
import { LightboxHost } from './shared/lightbox/lightbox-host/lightbox-host';
import { MenuHost } from './shared/menu/menu-host/menu-host';
import { ModalService } from './shared/modal/modal';
import { TooltipHost } from './shared/tooltip/tooltip-host/tooltip-host';
import { ToastHost } from './shared/toast/toast-host/toast-host';
import { SettingsDialog } from './settings/settings-dialog/settings-dialog';
import { SetupDialog } from './setup/setup-dialog/setup-dialog';
import { Sidebar } from './sidebar/sidebar/sidebar';
import { UpdateVeil } from './update/update-veil/update-veil';
import { Updates } from './update/updates';
import { Panel } from './panel/panel';
import { isTabKey } from './panel/tab-keys';
import { SidePanel } from './panel/side-panel/side-panel';

/** The window: the sidebar with projects and chats, the chat in the middle, the panel on the right. */
@Component({
  selector: 'mx-root',
  imports: [
    ChatView,
    LanguagePipe,
    LightboxHost,
    MenuHost,
    SettingsDialog,
    SetupDialog,
    SidePanel,
    Sidebar,
    ToastHost,
    TooltipHost,
    UpdateVeil,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  host: { '(document:keydown)': 'shortcut($event)' },
})
export class App implements OnInit {
  private readonly projects = inject(Projects);
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly openChats = inject(OpenChats);
  private readonly agentSettings = inject(AgentSettings);
  private readonly updates = inject(Updates);
  private readonly launcher = inject(Launcher);
  private readonly modelServerState = inject(ModelServerState);
  private readonly desktop = inject(Desktop);
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);
  private readonly panel = inject(Panel);
  protected readonly status = inject(ServerStatus);
  protected readonly appearance = inject(Appearance);
  protected readonly layout = inject(Layout);

  ngOnInit(): void {
    void this.loadProjectsAndChats();
    void this.panel.restore();
    this.agentSettings
      .load()
      .then(() => {
        // the agent's server does not answer: once a look whether another one runs here (the launcher follows it)
        const settings = this.agentSettings.answer();
        if (settings && !settings.server.online && !settings.setup_needed) void this.launcher.load();
      })
      .catch(() => undefined);
    this.updates.start();
    this.status.start();
    this.modelServerState.watch();
    this.desktop.onCloseAsked((running, model) => this.askToClose(running, model));
  }

  /**
   * The window closes and would leave something running: chats that still work, a model started from here. The answer
   * is one of CLOSE_ANSWERS in desktop/electron/main.js, or 'cancel'.
   */
  protected async askToClose(running: number, model: string): Promise<string> {
    const turns = running ? await this.askAboutTurns(running) : 'close';
    if (!model || turns === 'background' || turns === 'cancel') return turns; // an answer in the background needs the model
    const left = await this.askAboutModel(model);
    if (left === 'cancel') return left;
    if (left === 'stays') return turns;
    return turns === 'stop' ? 'stop+model-off' : 'model-off';
  }

  /** It holds graphics memory after the window is gone: turn it off, or leave it ready for the next time. */
  private askAboutModel(model: string): Promise<string> {
    const t = (key: string, values?: Record<string, string | number>) => this.language.text(key, values);
    return this.modal
      .openModal<string>({
        title: t('window.modelLeft'),
        content: t('window.modelLeftDetail', { model }),
        buttons: [
          { name: t('window.modelOff'), kind: 'main', action: () => 'off' },
          { name: t('window.modelStays'), action: () => 'stays' },
          { name: t('window.cancel'), action: () => 'cancel' },
        ],
      })
      .then((answer) => answer ?? 'cancel');
  }

  /** Turns run: stop them, let them finish in the background, or stay open. */
  private askAboutTurns(running: number): Promise<string> {
    const t = (key: string, values?: Record<string, string | number>) => this.language.text(key, values);
    return this.modal
      .openModal<string>({
        title: t('window.stillWorking', { n: running }),
        content: t('window.stillWorkingDetail'),
        buttons: [
          { name: t('window.stopAndClose'), kind: 'danger', action: () => 'stop' },
          { name: t('window.letItFinish'), kind: 'main', action: () => 'background' },
          { name: t('window.cancel'), action: () => 'cancel' },
        ],
      })
      .then((answer) => answer ?? 'cancel');
  }

  /**
   * The window's keyboard shortcuts (Settings -> Chat lists them). Keys are matched by their place on the keyboard
   * (event.code), so they work in any keyboard layout.
   */
  protected shortcut(event: KeyboardEvent): void {
    const ctrl = event.ctrlKey || event.metaKey;
    if (!ctrl) return;
    const session = this.openChats.current();
    const key = event.code;
    const done = () => event.preventDefault();
    if (event.altKey && key === 'KeyN') this.chatSessions.startNew();
    else if (event.shiftKey && key === 'KeyN') void this.chatSessions.toggleGhost();
    else if (event.altKey && key === 'KeyK') this.layout.searchChats('');
    else if (event.altKey && key === 'KeyB') this.layout.setRail(!this.layout.rail());
    else if (event.altKey && key === 'KeyG') void this.chatSessions.askNewName(session);
    else if (event.shiftKey && key === 'KeyB') this.layout.togglePanel();
    else if (event.altKey && key === 'KeyP') this.panel.openFiles();
    else if (event.altKey && key === 'KeyT') this.panel.openBrowser();
    else if (this.layout.panelOpen() && isTabKey(event)) {
      if (key === 'Tab') this.panel.step(event.shiftKey ? -1 : 1);
      else this.panel.close(this.panel.active());
    } else if (key === 'Backquote') this.panel.openTerminal();
    else if (event.shiftKey && key === 'KeyA') this.archiveOpenChat();
    else if ((event.altKey && key === 'Comma') || key === 'Slash') this.layout.openSettings();
    else if (!event.altKey && (key === 'Equal' || key === 'NumpadAdd')) this.appearance.stepFontSize(1);
    else if (!event.altKey && (key === 'Minus' || key === 'NumpadSubtract')) this.appearance.stepFontSize(-1);
    else return;
    done();
  }

  private archiveOpenChat(): void {
    const chat = this.chatSessions.summaryOf(this.openChats.current());
    if (chat && !chat.ghost) this.chatSessions.archive(chat, !chat.archived).catch(() => undefined);
  }

  private async loadProjectsAndChats(): Promise<void> {
    await this.projects.load();
    await this.chats.load();
    this.chatSessions.reopenLast();
  }
}
