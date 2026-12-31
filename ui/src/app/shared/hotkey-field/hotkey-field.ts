import { Component, computed, input, model, signal } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../icon/icon';
import { heldKeys, readHotkey, showHotkey } from './read-hotkey';

/** A key combination, set by pressing it: a click, then the keys. Esc leaves it as it was, the cross takes it away. */
@Component({
  selector: 'mx-hotkey-field',
  imports: [Icon, LanguagePipe],
  templateUrl: './hotkey-field.html',
  styleUrl: './hotkey-field.scss',
})
export class HotkeyField {
  /** "ctrl+alt+space"; '' = none. */
  readonly value = model.required<string>();
  /** What it does, for screen readers (already in the user's language). */
  readonly label = input('');

  protected readonly listening = signal(false);
  /** The modifiers held so far, while it listens. */
  protected readonly held = signal<string[]>([]);
  protected readonly shown = computed(() => showHotkey(this.value()));
  protected readonly heldShown = computed(() => showHotkey(this.held().join('+')));

  protected listen(): void {
    this.held.set([]);
    this.listening.set(true);
  }

  protected stop(): void {
    this.listening.set(false);
  }

  protected pressed(event: KeyboardEvent): void {
    if (!this.listening()) return;
    // the window's own shortcuts and the settings' Esc do not get these keys
    event.preventDefault();
    event.stopPropagation();
    if (event.key === 'Escape') {
      this.stop();
      return;
    }
    this.held.set(heldKeys(event));
    const keys = readHotkey(event);
    if (!keys) return;
    this.value.set(keys);
    this.stop();
  }

  protected released(event: KeyboardEvent): void {
    if (this.listening()) this.held.set(heldKeys(event));
  }
}
