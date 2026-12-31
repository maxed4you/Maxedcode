import { Component, computed, inject } from '@angular/core';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Toasts } from '../../shared/toast/toasts';
import { FilesNote } from '../files-note/files-note';
import { readRule } from '../rule-form/make-rule';
import { RuleForm } from '../rule-form/rule-form';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

const KINDS = ['allow', 'ask', 'deny'] as const;
const LONGEST_RULE = 140;
const UNDO_TIME = 7000; // ms

/**
 * Settings -> Permissions: the rules that let a tool run without asking, forbid it, or always ask (the terminal's
 * /permissions, /allow, /deny). Rules of the window's own file can be removed; those of settings.json are edited there.
 */
@Component({
  imports: [FilesNote, Icon, LanguagePipe, RuleForm, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-perms-section',
  styleUrl: './perms-section.scss',
  templateUrl: './perms-section.html',
})
export class PermsSection {
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  protected readonly folderCli = inject(FolderCli);

  protected readonly groups = computed(() => {
    const rules = this.folderCli.data()?.rules;
    return KINDS.map((kind) => ({ kind, title: this.language.text('rule_' + kind), rules: rules?.[kind] ?? [] }));
  });

  /** A rule as people read it. */
  protected shown(rule: string): string {
    const text = readRule(rule).replace(/^(?:run|write|read)(?=:|$)/, (kind) => this.language.text('ruleFor_' + kind));
    return text.slice(0, LONGEST_RULE);
  }

  /** Gone at once; the toast can put it back. */
  protected async remove(kind: string, rule: string): Promise<void> {
    if (!(await this.folderCli.act({ do: 'rule-remove', kind, rule }))) return;
    this.toasts.show(this.language.text('setRemoved') + ': ' + this.shown(rule), UNDO_TIME, {
      label: this.language.text('takeBack'),
      run: () => void this.folderCli.act({ do: 'rule-add', kind, rule }),
    });
  }
}
