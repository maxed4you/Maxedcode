import { Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Panel } from '../../panel/panel';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

/**
 * Settings -> Memory: the shared memory every chat and terminal session reads (MEMORY.md, saved with Save), the
 * memory files of the chat's folder (a click opens one), and a note to add to them.
 */
@Component({
  imports: [FormField, LanguagePipe, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-memory-section',
  styleUrl: './memory-section.scss',
  templateUrl: './memory-section.html',
})
export class MemorySection {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);
  protected readonly folderCli = inject(FolderCli);

  private readonly saved = computed(() => String(this.agentSettings.answer()?.values['memory'] ?? ''));
  /** The shared memory and a new note, as typed. The memory starts as saved, and again after each save. */
  protected readonly texts = linkedSignal(() => ({ memory: this.saved(), note: '' }));
  protected readonly textsForm = form(this.texts);
  protected readonly changed = computed(() => this.texts().memory !== this.saved());
  protected readonly status = signal('');

  protected async save(): Promise<void> {
    const answer = await this.agentSettings
      .save({ memory: this.texts().memory })
      .catch((error) => ({ error: String(error.message ?? error) }));
    this.status.set(answer.error || this.language.text('saved'));
  }

  protected open(path: string): void {
    this.layout.settingsOpen.set(false);
    void this.panel.openPath(path);
  }

  protected async saveNote(): Promise<void> {
    const text = this.texts().note.trim();
    if (text && (await this.folderCli.act({ do: 'note', text }))) this.texts.update((texts) => ({ ...texts, note: '' }));
  }
}
