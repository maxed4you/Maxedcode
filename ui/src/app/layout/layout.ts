import { Service, computed, inject, signal } from '@angular/core';
import { WindowMemory } from '../window-memory/window-memory';

/** Below these widths the chat needs the sidebar's place: always, and while the side panel is open too. */
const NARROW = '(max-width: 759px)';
const NARROW_WITH_PANEL = '(max-width: 1099px)';

/** How the window is laid out now: the sidebar folded into a column of buttons, the settings dialog open. */
@Service()
export class Layout {
  private readonly memory = inject(WindowMemory);

  readonly settingsOpen = signal(false);
  /** The first-start dialog (no model server set up yet) is open. */
  readonly setupOpen = signal(false);
  /** The side panel on the right (files, terminal, browser) is open (remembered). */
  readonly panelOpen = signal(this.memory.get('panelOpen', false));

  private readonly narrow = this.windowIs(NARROW);
  private readonly narrowWithPanel = this.windowIs(NARROW_WITH_PANEL);
  /** No room for the sidebar beside the chat: it stays folded and opens over the chat. */
  readonly cramped = computed(() => this.narrow() || (this.panelOpen() && this.narrowWithPanel()));
  /** Folded by the user (remembered); a cramped window folds it without changing this. */
  private readonly folded = signal(this.memory.get('rail', false));
  private readonly openedOver = signal(false);
  /** The sidebar is a narrow column of buttons. */
  readonly rail = computed(() => (this.cramped() ? !this.openedOver() : this.folded()));
  /** The sidebar lies over the chat. */
  readonly sideOver = computed(() => this.cramped() && this.openedOver());
  /** The settings section to show: 'home' is the map of all of them, then general, chat, conn, cli ... */
  readonly settingsSection = signal('home');
  /** The tab asked for in that section ('' = its first one), and the row to point at there (its text). */
  readonly settingsTab = signal('');
  readonly settingsRow = signal('');

  /** Words to look for in the chats, asked from outside the sidebar (/search): the sidebar shows its search. */
  readonly searchRequest = signal<{ words: string } | null>(null);

  searchChats(words: string): void {
    this.setRail(false);
    this.searchRequest.set({ words });
  }

  /** Asks the input to take the focus (a quote was added to it, a card's button put text there). */
  readonly inputFocusRequests = signal(0);

  focusInput(): void {
    this.inputFocusRequests.update((n) => n + 1);
  }

  /** Opens the settings: at the map of all sections, or at a section, one of its tabs, one of its rows. */
  openSettings(section = 'home', tab = '', row = ''): void {
    this.settingsTab.set(tab);
    this.settingsRow.set(row);
    this.settingsSection.set(section);
    this.settingsOpen.set(true);
  }

  togglePanel(): void {
    this.setPanel(!this.panelOpen());
  }

  setPanel(open: boolean): void {
    this.panelOpen.set(open);
    this.memory.set('panelOpen', open);
  }

  setRail(folded: boolean): void {
    if (this.cramped()) {
      this.openedOver.set(!folded);
      return;
    }
    this.folded.set(folded);
    this.memory.set('rail', folded);
  }

  /** The sidebar that lies over the chat goes away; one beside the chat stays. */
  closeSideOver(): void {
    this.openedOver.set(false);
  }

  private windowIs(query: string) {
    const media = matchMedia(query);
    const matches = signal(media.matches);
    media.addEventListener('change', (event) => {
      matches.set(event.matches);
      this.closeSideOver();
    });
    return matches.asReadonly();
  }
}
