import { Component, computed, inject } from '@angular/core';
import { contextLabel, shortModelName } from '../../agent-settings/model-names';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Launcher } from '../launcher';

/** A job that ended this long ago (s) is not shown any more. */
const SHOWN_AFTER_END = 180;

/**
 * The start or stop of the program shown: what it does now, how long, a bar of how far a model load is, and the
 * program's own last line under it. A start of another program, or one that ended minutes ago, is not shown.
 */
@Component({
  imports: [LanguagePipe],
  selector: 'mx-launch-job',
  styleUrl: './launch-job.scss',
  templateUrl: './launch-job.html',
})
export class LaunchJob {
  protected readonly launcher = inject(Launcher);
  private readonly language = inject(Language);

  protected readonly job = computed(() => {
    const job = this.launcher.job();
    const shown = this.launcher.shown();
    if (!job) return null;
    if (job.result !== null && (job.kind !== shown?.kind || (job.age ?? 0) > SHOWN_AFTER_END)) return null;
    return job;
  });
  protected readonly running = computed(() => this.job()?.result === null);
  protected readonly ok = computed(() => !!this.job()?.result?.ok);
  /** What it does, in words. */
  protected readonly what = computed(() => {
    const job = this.job();
    if (!job) return '';
    const t = (key: string) => this.language.text(key);
    if (job.result === null) {
      if (job.do === 'stop') return t('runStopping');
      const percent = job.pct === null || job.pct === undefined ? '' : ' · ' + Math.round(job.pct) + '%';
      return t('runLoading') + (job.model ? ' ' + shortModelName(job.model) : '') + percent;
    }
    if (!job.result.ok) return t('runFailed') + ': ' + (job.result.error || job.result.text || '');
    if (job.do === 'stop') return t('runStopped');
    return t('runDone') + (job.result.model ? ': ' + job.result.model : '') + (job.result.ctx ? ' · ' + contextLabel(job.result.ctx) : '');
  });
  /** The program's own line (a command, its log), without what the head says already. */
  protected readonly line = computed(() =>
    String(this.job()?.lines[0] ?? '')
      .replace(/\s*…?\s*\d+ s(?= ·|$)/, '')
      .replace(/^(loading|waiting for) [^·]*(· )?/, ''),
  );
  protected readonly percent = computed(() => {
    const pct = this.job()?.pct;
    return pct === null || pct === undefined ? null : Math.max(3, Math.min(100, pct));
  });
}
