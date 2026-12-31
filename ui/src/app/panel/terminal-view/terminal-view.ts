import { Component, DestroyRef, ElementRef, afterNextRender, effect, inject, input, viewChild } from '@angular/core';
import { FitAddon } from '@xterm/addon-fit';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { Terminal } from '@xterm/xterm';
import { ToChat } from '../../chat/composer/to-chat';
import { Desktop } from '../../desktop/desktop';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ServerApi } from '../../server/server-api';
import { ServerError } from '../../server/server-error';
import { copyText } from '../../shared/clipboard';
import { Icon } from '../../shared/icon/icon';
import { LOCAL_PAGE } from '../constants/local-page';
import { PanelTab } from '../interfaces/panel-tab';
import { Panel } from '../panel';
import { isTabKey } from '../tab-keys';
import { screenText } from './screen-text';

/** The terminal's colours: dark in both themes, as terminals are. */
const THEME = { background: '#080808', foreground: '#d4d4d4', cursor: '#d4d4d4', selectionBackground: '#3a3f4b' };
/** A line in grey, for what the window itself says in the terminal. */
const grey = (text: string) => `\r\n\x1b[90m[${text}]\x1b[m\r\n`;

/** One piece of the terminal's output, as GET /api/pty-read streams it: text, or how the shell ended. */
interface TerminalOutput {
  at?: number;
  data?: string;
  exit?: number;
}

/**
 * A real terminal: the user's shell on a pseudo terminal of the server (webapp/pty.py), drawn by xterm.js. The server
 * keeps it while the page reloads or the chat changes (the tab attaches to it again); closing the tab ends it. What it
 * shows goes into the chat's message with a button; a file dropped on it becomes its path; Ctrl+C copies a selection.
 */
@Component({
  selector: 'mx-terminal-view',
  imports: [Icon, LanguagePipe],
  templateUrl: './terminal-view.html',
  styleUrl: './terminal-view.scss',
})
export class TerminalView {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly toChat = inject(ToChat);
  private readonly desktop = inject(Desktop);
  protected readonly panel = inject(Panel);
  private readonly screen = viewChild.required<ElementRef<HTMLElement>>('screen');

  readonly tab = input.required<PanelTab>();
  /** It is the tab shown now: it takes the keys, and fits its size. */
  readonly shown = input(false);

  private readonly terminal = new Terminal({
    fontFamily: "'Cascadia Mono', Consolas, 'SF Mono', Menlo, 'DejaVu Sans Mono', monospace",
    fontSize: 13,
    cursorBlink: true,
    scrollback: 3000,
    theme: THEME,
  });
  private readonly fit = new FitAddon();
  private readonly reading = new AbortController();
  private id = '';
  /** Read up to here: a new read goes on from it. */
  private offset = 0;
  private gone = false;
  /** Keys typed meanwhile, sent one request at a time in their order. */
  private queue = '';
  private sending = false;

  constructor() {
    this.terminal.loadAddon(this.fit);
    this.terminal.loadAddon(new WebLinksAddon((event, url) => this.openLink(event, url)));
    this.terminal.attachCustomKeyEventHandler((event) => !isTabKey(event) && !this.copies(event));
    this.terminal.onData((data) => this.send(data));
    this.terminal.onResize(({ cols, rows }) => {
      if (this.id) this.server.post('/api/pty-resize', { id: this.id, cols, rows }).catch(() => undefined);
    });
    afterNextRender(() => {
      const box = this.screen().nativeElement;
      this.terminal.open(box);
      new ResizeObserver(() => this.fitSize()).observe(box);
      this.fitSize();
      void this.start();
    });
    effect(() => {
      if (this.shown()) setTimeout(() => {
        this.fitSize();
        this.terminal.focus();
      });
    });
    inject(DestroyRef).onDestroy(() => this.end());
  }

  /** The selected text, else the end of what it shows, as a quote of the message. */
  protected addToChat(): void {
    this.toChat.quote(this.terminal.getSelection() || screenText(this.terminal.buffer.active), this.tab().label + ' · ' + this.tab().target);
    this.terminal.clearSelection();
  }

  /** A row of the file tree or a file of the system dropped here: its path is typed, as in any terminal. */
  protected dropped(event: DragEvent): void {
    const row = event.dataTransfer?.getData('text/x-path');
    const paths = row ? [row] : this.desktop.pathsOfFiles(event.dataTransfer?.files ?? []).filter(Boolean);
    if (!paths.length) return; // the input takes it
    event.preventDefault();
    this.send(paths.map((path) => (/[^\w:\\/.-]/.test(path) ? `"${path}"` : path)).join(' '));
    this.terminal.focus();
  }

  private openLink(event: MouseEvent, url: string): void {
    if (LOCAL_PAGE.test(url) && !event.ctrlKey) this.panel.openBrowser(url.replace('0.0.0.0', 'localhost'));
    else open(url, '_blank', 'noopener,noreferrer');
  }

  /** Ctrl+C with a selection copies it, as in Windows Terminal; without one it interrupts the program. */
  private copies(event: KeyboardEvent): boolean {
    if (event.type !== 'keydown' || !event.ctrlKey || event.altKey || event.code !== 'KeyC' || !this.terminal.hasSelection()) return false;
    void copyText(this.terminal.getSelection());
    this.terminal.clearSelection();
    event.preventDefault();
    return true;
  }

  /** Attaches to the server's terminal of the tab, or opens a new one in its folder. */
  private async start(): Promise<void> {
    const tab = this.tab();
    if (tab.terminalId) {
      this.id = tab.terminalId;
      void this.read();
      return;
    }
    const { cols, rows } = this.terminal;
    const opened = await this.server
      .post<{ id?: string; error?: string }>('/api/pty-open', { cwd: tab.target, cols, rows })
      .catch((error: unknown) => ({ id: undefined, error: String(error) }));
    if (!opened.id) {
      this.terminal.write(this.language.text('termFail') + ': ' + (opened.error || '?') + '\r\n');
      return;
    }
    this.id = opened.id;
    void this.read();
    if (tab.command) setTimeout(() => this.send(tab.command!), 700); // the shell's prompt first
  }

  /** Follows the output; the stream ends now and then (the server's time limit), and is opened again. */
  private async read(): Promise<void> {
    while (!this.gone) {
      try {
        await this.server.readLines(`/api/pty-read?id=${encodeURIComponent(this.id)}&from=${this.offset}`, null, (line) => this.show(line as TerminalOutput), this.reading.signal);
        await pause(1000);
      } catch (error) {
        if (this.gone) return;
        if (error instanceof ServerError && error.status === 404) {
          this.gone = true;
          this.terminal.write(grey(this.language.text('termGone')));
          return;
        }
        await pause(2000);
      }
    }
  }

  private show(output: TerminalOutput): void {
    if (output.data) {
      this.terminal.write(output.data);
      this.offset = output.at ?? this.offset;
    }
    if (output.exit !== undefined) {
      this.gone = true;
      this.terminal.write(grey(this.language.text('termExit') + ' ' + output.exit));
    }
  }

  private send(data: string): void {
    this.queue += data;
    void this.sendQueued();
  }

  private async sendQueued(): Promise<void> {
    if (!this.id || this.sending || !this.queue) return;
    const data = this.queue;
    this.queue = '';
    this.sending = true;
    await this.server.post('/api/pty-write', { id: this.id, data }).catch(() => undefined);
    this.sending = false;
    void this.sendQueued();
  }

  /** Fits the rows and columns to the tab's size (not while it is hidden: it has no size then). */
  private fitSize(): void {
    const box = this.screen().nativeElement;
    if (box.offsetWidth > 20 && box.offsetHeight > 20) this.fit.fit();
  }

  private end(): void {
    this.gone = true;
    this.reading.abort();
    this.terminal.dispose();
    if (this.id) this.server.post('/api/pty-close', { id: this.id }).catch(() => undefined);
  }
}

function pause(milliseconds: number): Promise<void> {
  return new Promise((done) => setTimeout(done, milliseconds));
}
