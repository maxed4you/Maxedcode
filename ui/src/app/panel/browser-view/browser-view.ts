import { Component, DestroyRef, ElementRef, afterNextRender, computed, effect, inject, input, signal, viewChild } from '@angular/core';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { ToChat } from '../../chat/composer/to-chat';
import { SideQuestions } from '../../chat/side-questions/side-questions';
import { Desktop } from '../../desktop/desktop';
import { BrowserTabState } from '../../desktop/interfaces/browser-tab-state';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { Lightbox } from '../../shared/lightbox/lightbox';
import { Menus } from '../../shared/menu/menus';
import { Toasts } from '../../shared/toast/toasts';
import { Updates } from '../../update/updates';
import { WindowMemory } from '../../window-memory/window-memory';
import { browserAddress } from '../browser-address';
import { PanelTab } from '../interfaces/panel-tab';
import { Panel } from '../panel';

/** A page opened before: the Browser tab offers it again. */
interface LastPage {
  url: string;
  title: string;
}

/**
 * A web page in the panel. In the desktop window it is a real browser of its own, laid by the window over the tab's
 * area (desktop/electron/browser-tabs.js): any site opens. The page keeps the address bar and tells the window where
 * the area is; the window reports the address, title and history back. In a plain browser tab it is a frame
 * (sandboxed unless turned off) with the history this tab made; a site that refuses frames shows the browser's error.
 */
@Component({
  selector: 'mx-browser-view',
  imports: [Icon, LanguagePipe],
  templateUrl: './browser-view.html',
  styleUrl: './browser-view.scss',
})
export class BrowserView {
  protected readonly desktop = inject(Desktop);
  private readonly panel = inject(Panel);
  private readonly language = inject(Language);
  private readonly memory = inject(WindowMemory);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly menus = inject(Menus);
  private readonly layout = inject(Layout);
  private readonly lightbox = inject(Lightbox);
  private readonly sideQuestions = inject(SideQuestions);
  private readonly updates = inject(Updates);
  private readonly toChat = inject(ToChat);
  private readonly toasts = inject(Toasts);
  private readonly area = viewChild<ElementRef<HTMLElement>>('area');
  private readonly field = viewChild.required<ElementRef<HTMLInputElement>>('field');

  readonly tab = input.required<PanelTab>();
  /** It is the tab shown now. */
  readonly shown = input(false);

  /** The address shown (the page's, or what is being typed). */
  protected readonly address = signal('');
  protected readonly canGoBack = signal(false);
  protected readonly canGoForward = signal(false);
  protected readonly loading = signal(false);
  /** What went wrong: a text already in the user's language. */
  protected readonly failure = signal('');
  /** No page was opened yet. */
  protected readonly blank = signal(true);
  protected readonly lastPage = signal<LastPage | null>(this.memory.get<LastPage | null>('browserLast', null));
  /** The frame's page (plain browser tab only), its history and whether it is sandboxed. */
  protected readonly frameUrl = signal<SafeResourceUrl | null>(null);
  protected readonly sandboxed = signal(true);
  private history: string[] = [];
  private position = -1;
  private url = '';

  /** Something is shown over the panel: the desktop window's own browser would cover it, so it hides meanwhile. */
  private readonly covered = computed(
    () =>
      !!this.menus.current() ||
      this.layout.settingsOpen() ||
      this.layout.setupOpen() ||
      this.layout.sideOver() ||
      this.lightbox.isOpen() ||
      !!this.sideQuestions.popup() ||
      !!this.updates.installing(),
  );

  constructor() {
    if (this.desktop.available) {
      this.desktop.onBrowserTabState((state) => {
        if (state.id === this.tab().id) this.showState(state);
      });
      effect(() => this.place());
      afterNextRender(() => {
        new ResizeObserver(() => this.place()).observe(this.area()!.nativeElement);
        addEventListener('resize', this.placeNow);
      });
      inject(DestroyRef).onDestroy(() => {
        removeEventListener('resize', this.placeNow);
        this.desktop.browserTab({ browser: 'close', id: this.tab().id });
      });
    }
    afterNextRender(() => {
      if (this.tab().target) this.open(this.tab().target);
      else this.field().nativeElement.focus();
    });
  }

  protected go(event: Event): void {
    event.preventDefault();
    this.open(this.field().nativeElement.value);
  }

  protected back(): void {
    if (this.desktop.available) this.desktop.browserTab({ browser: 'back', id: this.tab().id });
    else if (this.position > 0) this.showFrame(--this.position);
  }

  protected forward(): void {
    if (this.desktop.available) this.desktop.browserTab({ browser: 'forward', id: this.tab().id });
    else if (this.position < this.history.length - 1) this.showFrame(++this.position);
  }

  protected reload(): void {
    if (this.desktop.available) this.desktop.browserTab({ browser: this.loading() ? 'stop' : 'reload', id: this.tab().id });
    else if (this.position >= 0) this.showFrame(this.position);
  }

  /** The page in the system's own browser. */
  protected openOutside(): void {
    if (this.url) open(this.url, '_blank', 'noopener,noreferrer');
  }

  /** The page into the chat's message: its address; in the desktop window its text (or what is selected) and a picture. */
  protected toChatMenu(button: HTMLElement): void {
    if (!this.desktop.available) {
      this.toChat.text(this.url + ' ');
      return;
    }
    const t = (key: string) => this.language.text(key);
    this.menus.show(
      button,
      [
        { label: t('bChatLink'), icon: 'link', run: () => this.toChat.text(this.url + ' ') },
        { label: t('bChatText'), sub: t('bChatTextSub'), icon: 'quoteMark', run: () => this.textToChat() },
        { label: t('bChatPicture'), icon: 'image', run: () => this.pictureToChat() },
      ],
      { align: 'right' },
    );
  }

  private async textToChat(): Promise<void> {
    const text = await this.desktop.textOfBrowserTab(this.tab().id);
    if (text.trim()) this.toChat.quote(text, this.url);
    else this.toasts.show(this.language.text('bChatNothing'));
  }

  private async pictureToChat(): Promise<void> {
    const picture = await this.desktop.pictureOfBrowserTab(this.tab().id, 'page.png');
    if (picture) this.toChat.picture(picture);
    else this.toasts.show(this.language.text('bChatNothing'));
  }

  protected toggleSandbox(): void {
    this.sandboxed.update((on) => !on);
    if (this.position >= 0) this.showFrame(this.position);
  }

  protected open(typed: string): void {
    const page = browserAddress(typed, location.origin);
    if ('error' in page) {
      this.failure.set(this.language.text(page.error));
      return;
    }
    this.failure.set('');
    this.blank.set(false);
    this.address.set(page.url);
    this.field().nativeElement.blur();
    this.remember(page.url, page.title);
    if (this.desktop.available) {
      this.desktop.browserTab({ browser: 'open', id: this.tab().id, url: page.url });
      this.place();
      return;
    }
    if (this.history[this.position] !== page.url) {
      this.history = [...this.history.slice(0, this.position + 1), page.url].slice(-100);
      this.position = this.history.length - 1;
    }
    this.showFrame(this.position);
  }

  private showFrame(position: number): void {
    const url = this.history[position];
    this.url = url;
    this.address.set(url);
    this.canGoBack.set(position > 0);
    this.canGoForward.set(position < this.history.length - 1);
    // a new value makes the frame load it again, even the same address
    this.frameUrl.set(null);
    setTimeout(() => this.frameUrl.set(this.sanitizer.bypassSecurityTrustResourceUrl(url)));
  }

  /** What the desktop window says about its page. */
  private showState(state: BrowserTabState): void {
    this.url = state.url || '';
    this.loading.set(!!state.loading);
    if (document.activeElement !== this.field().nativeElement) this.address.set(this.url);
    this.canGoBack.set(state.back);
    this.canGoForward.set(state.forward);
    this.failure.set(state.error ? this.language.text('bLoadFail') + ` (${state.error})` : '');
    const page = browserAddress(this.url, location.origin);
    const title = state.title && !/^https?:/.test(state.title) ? state.title : 'title' in page ? page.title : '';
    if (this.url) this.remember(this.url, title);
  }

  /** The tab's name and the page offered next time. */
  private remember(url: string, title: string): void {
    const name = title || this.language.text('browser');
    if (name !== this.tab().label || url !== this.tab().target) this.panel.rename(this.tab().id, name, url);
    this.memory.set('browserLast', { url, title: name });
  }

  /** Tells the desktop window where the page goes, and whether it is seen. */
  private place(): void {
    const area = this.area();
    if (!area) return;
    const box = area.nativeElement.getBoundingClientRect();
    const visible = this.shown() && !this.blank() && !this.covered() && box.width > 4 && box.height > 4;
    this.desktop.browserTab({ browser: 'bounds', id: this.tab().id, visible, x: box.left, y: box.top, w: box.width, h: box.height });
  }

  private readonly placeNow = () => this.place();
}
