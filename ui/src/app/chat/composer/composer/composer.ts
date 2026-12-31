import { Component, ElementRef, afterRenderEffect, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { ModelServerState } from '../../../agent-settings/model-server-state';
import { shortModelName } from '../../../agent-settings/model-names';
import { Desktop } from '../../../desktop/desktop';
import { Dialogs } from '../../../desktop/dialogs';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { LaunchJob } from '../../../launch/launch-job/launch-job';
import { Launcher } from '../../../launch/launcher';
import { Layout } from '../../../layout/layout';
import { Projects } from '../../../projects/projects';
import { ServerApi } from '../../../server/server-api';
import { Icon } from '../../../shared/icon/icon';
import { Lightbox } from '../../../shared/lightbox/lightbox';
import { MenuEntry } from '../../../shared/menu/interfaces/menu-entry';
import { Menus } from '../../../shared/menu/menus';
import { Toasts } from '../../../shared/toast/toasts';
import { CliCommands } from '../../commands/cli-commands';
import { Commands } from '../../commands/commands';
import { WINDOW_COMMANDS } from '../../commands/constants/window-commands';
import { shortDescription } from '../../commands/short-description';
import { TurnCommands } from '../../commands/turn-commands';
import { AttachmentCard } from '../../message/attachment-card/attachment-card';
import { PICTURE } from '../../message/constants/picture-files';
import { mention } from '../../message/mention';
import { fileName, joinMessage } from '../../message/message-format';
import { QuoteCard } from '../../message/quote-card/quote-card';
import { ChatSessions } from '../../session/chat-sessions';
import { ChatSession } from '../../session/chat-session';
import { ChatMode } from '../../session/interfaces/chat-mode';
import { OpenChats } from '../../session/open-chats';
import { Seats } from '../../session/seats';
import { Turns } from '../../session/turns';
import { SideQuestions } from '../../side-questions/side-questions';
import { Drafts } from '../drafts';
import { Draft } from '../interfaces/draft';
import { fitEffort } from '../fit-effort';
import { Upload } from '../interfaces/upload';
import { ModelMenu } from '../model-menu/model-menu';
import { QueueList } from '../queue-list/queue-list';
import { StatusLine } from '../status-line/status-line';
import { Uploads } from '../uploads';
import { VoiceButtons } from '../../../voice/voice-buttons/voice-buttons';
import { VoiceHearing } from '../../../voice/voice-hearing/voice-hearing';

const TALLEST = 280; // px: a longer message scrolls inside the input
const MOST_COMMANDS = 30;
const MOST_FILES = 12;
const FIND_DELAY = 120; // ms after the last key before the files are looked for
const ESCAPE_AGAIN = 900; // ms: a second Esc this soon stops the turn
const MODES: ChatMode[] = ['manual', 'accept-edits', 'auto', 'plan'];
const MODE_HINTS: Record<ChatMode, string> = { manual: 'manualSub', 'accept-edits': 'editsSub', auto: 'autoSub', plan: 'planSub' };

/** A file the "@" menu offers (GET /api/find). */
interface FoundFile {
  path: string;
  rel: string;
  dir?: boolean;
}

/**
 * The input under the chat: the message and what goes with it (quotes, files, uploads), the messages that wait,
 * and the bar with the mode, the model and its effort level, and the send / stop button. "/" opens the commands,
 * "@" the files of the chat's folder. Files can be pasted or dropped in.
 *
 * Enter sends; while a turn runs a message goes into it (Settings -> Chat says how), and with nothing typed the
 * button stops the turn. Esc twice stops it too.
 */
@Component({
  selector: 'mx-composer',
  imports: [AttachmentCard, Icon, LanguagePipe, LaunchJob, ModelMenu, QueueList, QuoteCard, StatusLine, VoiceButtons, VoiceHearing],
  templateUrl: './composer.html',
  styleUrl: './composer.scss',
  host: {
    '(document:keydown.escape)': 'onEscape($event)',
    '(document:dragover)': 'onDragOver($event)',
    '(document:dragleave)': 'onDragLeave($event)',
    '(document:drop)': 'onDrop($event)',
  },
})
export class Composer {
  private readonly openChats = inject(OpenChats);
  private readonly drafts = inject(Drafts);
  private readonly uploadList = inject(Uploads);
  private readonly turns = inject(Turns);
  private readonly commands = inject(Commands);
  private readonly turnCommands = inject(TurnCommands);
  private readonly cliCommands = inject(CliCommands);
  private readonly chatSessions = inject(ChatSessions);
  private readonly seats = inject(Seats);
  private readonly agentSettings = inject(AgentSettings);
  private readonly modelServerState = inject(ModelServerState);
  protected readonly launcher = inject(Launcher);
  private readonly projects = inject(Projects);
  private readonly menus = inject(Menus);
  private readonly lightbox = inject(Lightbox);
  private readonly sideQuestions = inject(SideQuestions);
  private readonly layout = inject(Layout);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private readonly server = inject(ServerApi);
  private readonly dialogs = inject(Dialogs);
  private readonly desktop = inject(Desktop);

  private readonly input = viewChild.required<ElementRef<HTMLTextAreaElement>>('input');
  private readonly box = viewChild.required<ElementRef<HTMLElement>>('box');
  private readonly imagePicker = viewChild.required<ElementRef<HTMLInputElement>>('imagePicker');

  protected readonly session = this.openChats.current;
  protected readonly draft = computed(() => this.drafts.of(this.session())());
  protected readonly uploads = computed(() => this.uploadList.of(this.session())());
  protected readonly modelMenuOpen = signal(false);
  /** Files are dragged over the window. */
  protected readonly dropping = signal(false);

  protected readonly hasDraft = computed(() => {
    const draft = this.draft();
    return !!(draft.text.trim() || draft.files.length || draft.quotes.length || this.uploads().length);
  });
  /** With nothing typed, the button stops the running turn. */
  protected readonly stops = computed(() => this.session().running() && !this.hasDraft());
  protected readonly modelName = computed(() => {
    const model = this.agentSettings.model();
    const name = model && model !== 'local' ? shortModelName(model) : '';
    return name.length > 28 ? name.slice(0, 27) + '…' : name || 'maxedcode';
  });
  protected readonly modelTitle = computed(() => this.agentSettings.model() + '\n' + this.agentSettings.address());
  protected readonly effortKey = computed(
    () => 'effort.' + fitEffort(this.session().effort() || this.agentSettings.defaultEffort(), this.agentSettings.efforts()),
  );
  protected readonly placeholderKey = computed(() => (this.session().isEmpty() ? 'placeholderNew' : 'placeholder'));

  /** Send was pressed while files still went up: the message goes once they are there. */
  private sendWhenUploaded: unknown = null;
  private lastEscape = 0;
  private findTimer: ReturnType<typeof setTimeout> | undefined;

  constructor() {
    // the "/" menu offers the skills and commands of the chat's folder
    effect(() => {
      const folder = this.session().cwd() || this.projects.folder();
      if (folder) void untracked(() => this.cliCommands.load(folder));
    });
    // the input is as tall as its text (a draft put back from outside too)
    afterRenderEffect(() => {
      this.draft(); // read: the effect runs again when the draft changes
      this.autosize();
    });
    effect(() => {
      if (this.layout.inputFocusRequests()) untracked(() => this.input().nativeElement.focus());
    });
    // files that were still going up when Send was pressed
    effect(() => {
      const uploads = this.uploads();
      untracked(() => {
        if (this.sendWhenUploaded !== this.session()) return;
        if (uploads.some((upload) => upload.error)) {
          this.sendWhenUploaded = null;
          this.toasts.show(this.language.text('attFix'), 3000);
        } else if (!uploads.length) {
          this.sendWhenUploaded = null;
          this.submit();
        }
      });
    });
  }

  protected typed(text: string): void {
    this.drafts.change(this.session(), { text });
    this.inputMenus();
  }

  protected onKey(event: KeyboardEvent): void {
    if (this.menus.current()?.options.keyboard) return; // the "/" or "@" menu takes Enter, Tab and the arrows
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      // nothing typed: the side answer that was read goes, not the running turn
      if (!this.hasDraft() && this.sideQuestions.dismiss(this.session())) return;
      this.submit();
    }
  }

  protected submit(): void {
    const session = this.session();
    const draft = this.draft();
    if (!this.hasDraft()) {
      if (session.running()) this.turns.stop(session);
      return;
    }
    if (this.uploads().some((upload) => upload.error)) {
      this.toasts.show(this.language.text('attFix'), 3000);
      return;
    }
    if (this.uploads().length) {
      this.sendWhenUploaded = session;
      this.toasts.show(this.language.text('attWait'), 2500);
      return;
    }
    let text = draft.text.trim();
    if (this.commands.isCommandOnly(text)) {
      this.drafts.change(session, { text: '' }); // "/effort high" takes no files: they stay for the next message
    } else {
      text = joinMessage(text, draft.quotes, draft.files);
      this.drafts.clear(session);
    }
    this.menus.close();
    if (session.running() && this.turnCommands.startsTurn(text)) {
      this.turns.queueAfter(session, { text }); // /compact, a skill ...: a turn of its own, after this one
      return;
    }
    if (this.commands.handle(session, text)) return;
    if (session.running()) this.turns.deliver(session, { text });
    else void this.runWhenTheModelAnswers(session, text, draft);
  }

  /** A turn starts only when the model server answers: off here, the message goes back into the input and the
   * person is asked what to start (ModelServerState), as in the terminal; it goes by itself once the model is ready. */
  private async runWhenTheModelAnswers(session: ChatSession, text: string, draft: Draft): Promise<void> {
    const sendWaiting = () => {
      if (session.running() || this.drafts.of(session)().text !== draft.text) return; // changed or sent meanwhile
      this.drafts.clear(session);
      this.turns.run(session, text);
    };
    if (await this.modelServerState.ready(sendWaiting)) {
      this.turns.run(session, text);
      return;
    }
    this.drafts.change(session, draft);
    this.layout.focusInput();
  }

  /** As in the terminal: Esc closes a side answer, then takes back the unread messages, then twice in a row stops the turn. */
  protected onEscape(event: Event): void {
    const busy = this.menus.current() || this.lightbox.isOpen() || this.layout.settingsOpen();
    if (event.defaultPrevented || busy || this.modelMenuOpen()) return;
    const session = this.session();
    if (this.sideQuestions.dismiss(session) || !session.running()) return;
    if (session.steers().length) {
      [...session.steers()].reverse().forEach((steer) => this.turns.takeBack(session, steer, true));
      return;
    }
    if (Date.now() - this.lastEscape < ESCAPE_AGAIN) {
      this.lastEscape = 0;
      this.turns.stop(session);
    } else {
      this.lastEscape = Date.now();
      this.toasts.show(this.language.text('escAgain'));
    }
  }

  // ── the bar ──

  protected modeMenu(button: HTMLElement): void {
    const session = this.session();
    this.menus.show(
      button,
      MODES.map((mode) => ({
        label: this.language.text('mode.' + mode),
        sub: this.language.text(MODE_HINTS[mode]),
        checked: session.mode() === mode,
        run: () => this.seats.setMode(session, mode),
      })),
    );
  }

  protected attachMenu(button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    const newChat = !this.session().id();
    this.menus.show(button, [
      { label: t('attachImage'), icon: 'image', value: 'Ctrl+V', run: () => this.imagePicker().nativeElement.click() },
      { label: t('attachFile'), icon: 'file', run: () => this.pickFiles() },
      '-',
      { label: t('attachMention'), icon: 'search', value: '@', run: () => this.startWith('@') },
      { label: t('attachCommand'), icon: 'terminal', value: '/', run: () => this.startWith('/') },
      newChat && '-',
      newChat && { label: t('attachFolder'), icon: 'folderOpen', run: () => this.pickFolder() },
    ]);
  }

  protected removeQuote(index: number): void {
    this.drafts.change(this.session(), { quotes: this.draft().quotes.filter((_, n) => n !== index) });
    this.input().nativeElement.focus();
  }

  protected removeFile(path: string): void {
    this.drafts.change(this.session(), { files: this.draft().files.filter((file) => file.path !== path) });
    this.input().nativeElement.focus();
  }

  protected removeUpload(upload: Upload): void {
    this.uploadList.remove(this.session(), upload);
  }

  protected retryUpload(upload: Upload): void {
    this.uploadList.retry(this.session(), upload);
  }

  /** A press on the empty part of the box puts the caret in the input. */
  protected focusFromBox(event: MouseEvent): void {
    const target = event.target as HTMLElement;
    if (target === event.currentTarget || target.classList.contains('bar') || target.classList.contains('grow') || target.classList.contains('attached')) {
      event.preventDefault();
      this.input().nativeElement.focus();
    }
  }

  // ── files ──

  protected picturesPicked(picker: HTMLInputElement): void {
    if (picker.files?.length) this.uploadList.start(this.session(), Array.from(picker.files));
    picker.value = '';
    this.input().nativeElement.focus();
  }

  protected onPaste(event: ClipboardEvent): void {
    const data = event.clipboardData;
    // cells and formatted text come with a picture of themselves: the text is what was copied
    const cells = data?.getData('text/plain') && data.getData('text/html');
    if (data?.files.length && !cells) {
      event.preventDefault();
      this.uploadList.start(this.session(), Array.from(data.files));
    }
  }

  protected onDragOver(event: DragEvent): void {
    if (!carriesFiles(event)) return;
    event.preventDefault(); // the window never opens a dropped file itself
    this.dropping.set(!inSidebar(event));
  }

  protected onDragLeave(event: DragEvent): void {
    if (!event.relatedTarget) this.dropping.set(false);
  }

  /**
   * A file dropped anywhere is attached; a folder becomes its path in the message (dropped on the sidebar it opens
   * as a project). Only the app window knows the paths: in a browser tab a folder cannot be dropped.
   */
  protected onDrop(event: DragEvent): void {
    this.dropping.set(false);
    if (event.defaultPrevented || !carriesFiles(event)) return; // a sidebar row took it (a chat moved)
    event.preventDefault();
    const transfer = event.dataTransfer!;
    const session = this.session();
    const fromPanel = transfer.getData('text/x-path'); // a row of the side panel's file tree
    if (fromPanel) {
      if (PICTURE.test(fromPanel)) this.drafts.addFiles(session, [{ path: fromPanel, name: fileName(fromPanel) }]);
      else this.insertAtCursor(mention(fromPanel));
      return;
    }
    const files = Array.from(transfer.files);
    const folders = Array.from(transfer.items ?? []).map(isFolder);
    const paths = this.desktop.pathsOfFiles(files);
    const toUpload: File[] = [];
    files.forEach((file, n) => {
      const path = paths[n];
      if (folders[n] && path && inSidebar(event)) this.chatSessions.startIn(path);
      else if (folders[n] && path) this.insertAtCursor(mention(path));
      else if (folders[n]) this.toasts.show(this.language.text('dropFolderApp'));
      else toUpload.push(file);
    });
    if (toUpload.length) this.uploadList.start(session, toUpload);
  }

  private async pickFiles(): Promise<void> {
    const paths = await this.dialogs.pickFiles(this.session().cwd() || this.projects.folder());
    this.drafts.addFiles(this.session(), paths.map((path) => ({ path, name: fileName(path) })));
    this.input().nativeElement.focus();
  }

  private async pickFolder(): Promise<void> {
    const picked = await this.dialogs.pickFolder(this.projects.folder(), this.language.text('addFolder'));
    if (picked) this.chatSessions.startIn(picked);
  }

  // ── "/" and "@" ──

  /** "@" or "/" typed by the menu: the same suggestions as typed by hand. A command stands only at the start. */
  private startWith(character: '@' | '/'): void {
    const field = this.input().nativeElement;
    if (character === '/') {
      if (field.value.trim()) {
        this.toasts.show('/ — ' + this.language.text('commands'));
        return;
      }
      field.value = '';
    }
    const before = field.value.slice(0, field.selectionStart);
    this.insertAtCursor((character === '@' && /\S$/.test(before) ? ' ' : '') + character);
    this.inputMenus();
  }

  private inputMenus(): void {
    const field = this.input().nativeElement;
    const before = field.value.slice(0, field.selectionStart);
    const slash = before.match(/^\/([\w-]*)$/);
    const at = before.match(/(^|\s)@([^\s@"]*)$/);
    clearTimeout(this.findTimer);
    if (slash) this.commandMenu(slash[1].toLowerCase());
    else if (at) this.findTimer = setTimeout(() => this.fileMenu(at[2]), FIND_DELAY);
    else if (this.menus.current()?.options.keyboard) this.menus.close();
  }

  private commandMenu(word: string): void {
    const t = (key: string) => this.language.text(key);
    const windowCommands = WINDOW_COMMANDS.filter((command) => word || !command.onlyWhenTyped).map((command) => ({
      name: command.name,
      sub: t(command.textKey),
      kind: '',
      detail: '',
    }));
    const folderCommands = this.cliCommands.list().map((command) => {
      const sub = shortDescription(command.description);
      return { name: command.name, sub, kind: t(command.kind === 'skill' ? 'cmdSkill' : 'cmdCustom'), detail: command.description !== sub ? command.description : '' };
    });
    const found = [...windowCommands, ...folderCommands].filter((command) => command.name.toLowerCase().startsWith(word)).slice(0, MOST_COMMANDS);
    if (!found.length) {
      this.menus.close();
      return;
    }
    const entries: MenuEntry[] = [
      { heading: t('commands') },
      ...found.map((command) => ({
        label: '/' + command.name,
        sub: command.sub,
        value: command.kind,
        detail: command.detail,
        run: () => this.replaceBeforeCursor('/' + command.name + ' '),
      })),
    ];
    this.menus.show(this.box().nativeElement, entries, { keyboard: true, cssClass: 'compact' });
  }

  private async fileMenu(query: string): Promise<void> {
    const folder = this.session().cwd() || this.projects.folder();
    const files = await this.server
      .get<FoundFile[]>('/api/find?root=' + encodeURIComponent(folder) + '&q=' + encodeURIComponent(query))
      .catch(() => []);
    const field = this.input().nativeElement;
    const still = field.value.slice(0, field.selectionStart).match(/(^|\s)@([^\s@"]*)$/);
    if (!still || still[2] !== query) return; // typed on meanwhile
    if (!Array.isArray(files) || !files.length) {
      this.menus.close();
      return;
    }
    const start = field.selectionStart - query.length - 1;
    const entries: MenuEntry[] = [
      { heading: this.language.text('filesHead') },
      ...files.slice(0, MOST_FILES).map((file) => ({
        label: file.rel,
        icon: file.dir ? 'folder' : 'file',
        run: () => this.replaceRange(start, field.selectionStart, mention(file.path)),
      })),
    ];
    this.menus.show(this.box().nativeElement, entries, { keyboard: true, cssClass: 'compact' });
  }

  // ── the text ──

  private insertAtCursor(text: string): void {
    const field = this.input().nativeElement;
    this.replaceRange(field.selectionStart, field.selectionEnd, text);
  }

  /** The command typed so far becomes the one picked. */
  private replaceBeforeCursor(text: string): void {
    this.replaceRange(0, this.input().nativeElement.selectionStart, text);
  }

  private replaceRange(start: number, end: number, text: string): void {
    const field = this.input().nativeElement;
    field.value = field.value.slice(0, start) + text + field.value.slice(end);
    field.selectionStart = field.selectionEnd = start + text.length;
    field.focus();
    this.drafts.change(this.session(), { text: field.value });
  }

  private autosize(): void {
    const field = this.input().nativeElement;
    field.style.height = 'auto';
    field.style.height = Math.min(field.scrollHeight, TALLEST) + 'px';
  }
}

function carriesFiles(event: DragEvent): boolean {
  const types = Array.from(event.dataTransfer?.types ?? []);
  return types.includes('Files') || types.includes('text/x-path');
}

function inSidebar(event: DragEvent): boolean {
  return !!(event.target as HTMLElement | null)?.closest?.('mx-sidebar');
}

function isFolder(item: DataTransferItem): boolean {
  try {
    return !!item.webkitGetAsEntry?.()?.isDirectory;
  } catch {
    return false;
  }
}
