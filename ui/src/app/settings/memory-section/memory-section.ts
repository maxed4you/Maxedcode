import { Component, computed, inject, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Panel } from '../../panel/panel';
import { Icon } from '../../shared/icon/icon';
import { Toasts } from '../../shared/toast/toasts';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

/**
 * Settings -> Memory: the shared memory every chat and terminal session reads (MEMORY.md, kept when the field is
 * left), the memory files of the chat's folder (a click opens one), and a note to add to them.
 */
@Component({
  imports: [FormField, Icon, LanguagePipe, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-memory-section',
  styleUrl: './memory-section.scss',
  templateUrl: './memory-section.html',
})
export class MemorySection {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);
  private readonly toasts = inject(Toasts);
  protected readonly folderCli = inject(FolderCli);

  protected readonly saved = computed(() => String(this.agentSettings.answer()?.values['memory'] ?? ''));
  /** The note being added. */
  protected readonly newNote = signal({ note: '' });
  protected readonly noteForm = form(this.newNote);

  /** The shared memory, as it is when its field is left. */
  protected async keep(memory: string): Promise<void> {
    const answer = await this.agentSettings.save({ memory }).catch((error) => ({ error: String(error.message ?? error) }));
    this.toasts.show(answer.error || this.language.text('saved'), answer.error ? 5000 : undefined);
  }

  protected open(path: string): void {
    this.layout.settingsOpen.set(false);
    void this.panel.openPath(path);
  }

  protected async saveNote(): Promise<void> {
    const text = this.newNote().note.trim();
    if (text && (await this.folderCli.act({ do: 'note', text }))) this.newNote.set({ note: '' });
  }
}
