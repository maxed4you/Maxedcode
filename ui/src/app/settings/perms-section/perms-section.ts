import { Component, computed, inject, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { PickButton } from '../../shared/pick-button/pick-button';
import { FilesNote } from '../files-note/files-note';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

const KINDS = ['allow', 'deny', 'ask'] as const;
const LONGEST_RULE = 140;

/**
 * Settings -> Permissions: the rules that let a tool run without asking, forbid it, or always ask (the terminal's
 * /permissions, /allow, /deny). Rules of the window's own file can be removed; those of settings.json are edited there.
 */
@Component({
  imports: [FilesNote, FormField, Icon, LanguagePipe, PickButton, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-perms-section',
  styleUrl: './perms-section.scss',
  templateUrl: './perms-section.html',
})
export class PermsSection {
  private readonly language = inject(Language);
  protected readonly folderCli = inject(FolderCli);

  protected readonly kinds = KINDS;
  protected readonly kindOptions = KINDS.map((kind) => ({ value: kind, label: kind }));
  /** The rule being added. */
  protected readonly newRule = signal({ kind: 'allow', rule: '' });
  protected readonly ruleForm = form(this.newRule);
  protected readonly groups = computed(() => {
    const rules = this.folderCli.data()?.rules;
    return KINDS.map((kind) => ({ kind, title: this.language.text('rule_' + kind), rules: rules?.[kind] ?? [] }));
  });

  /** A rule as people read it: without the escapes of settings.json. */
  protected shown(rule: string): string {
    return rule.replace(/\\(.)/g, '$1').slice(0, LONGEST_RULE);
  }

  protected remove(kind: string, rule: string): void {
    void this.folderCli.act({ do: 'rule-remove', kind, rule });
  }

  protected async add(): Promise<void> {
    const { kind, rule } = this.newRule();
    if (rule.trim() && (await this.folderCli.act({ do: 'rule-add', kind, rule: rule.trim() }))) this.newRule.set({ kind, rule: '' });
  }
}
