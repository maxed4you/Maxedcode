import { Service, Signal, WritableSignal, inject, signal } from '@angular/core';
import { Desktop } from '../../desktop/desktop';
import { Language } from '../../language/language';
import { ServerApi } from '../../server/server-api';
import { PICTURE } from '../message/constants/picture-files';
import { ChatSession } from '../session/chat-session';
import { UPLOAD_LIMIT } from './constants/upload-limit';
import { Drafts } from './drafts';
import { Upload } from './interfaces/upload';

/** What POST /api/upload answers: where the server keeps the file. */
interface Uploaded {
  path?: string;
  name?: string;
  size?: number;
  sha?: string;
  error?: string;
}

/**
 * Files pasted or dropped into the input go to the server first (POST /api/upload); once there they are attached
 * to the chat's draft like any other file. A failed one stays as a red card: a click tries again.
 * A file too big to copy is attached by its path, as the terminal does; a browser tab does not know the path.
 */
@Service()
export class Uploads {
  private readonly server = inject(ServerApi);
  private readonly drafts = inject(Drafts);
  private readonly desktop = inject(Desktop);
  private readonly language = inject(Language);
  private readonly lists = new WeakMap<ChatSession, WritableSignal<Upload[]>>();

  /** The chat's files still going up, or failed. */
  of(session: ChatSession): Signal<Upload[]> {
    return this.list(session);
  }

  start(session: ChatSession, files: File[]): void {
    for (const file of files) {
      const path = file.size > UPLOAD_LIMIT ? this.desktop.pathsOfFiles([file])[0] : '';
      if (path) {
        this.drafts.addFiles(session, [{ path, name: file.name, size: file.size }]);
        continue;
      }
      const upload: Upload = {
        file,
        name: file.name || 'file',
        size: file.size,
        previewUrl: PICTURE.test(file.name) ? URL.createObjectURL(file) : '',
        progress: 0,
        error: '',
      };
      this.list(session).update((all) => [...all, upload]);
      void this.send(session, upload);
    }
  }

  retry(session: ChatSession, upload: Upload): void {
    this.replace(session, upload, { ...upload, error: '', progress: 0 });
  }

  remove(session: ChatSession, upload: Upload): void {
    this.list(session).update((all) => all.filter((one) => one !== upload));
    if (upload.previewUrl) URL.revokeObjectURL(upload.previewUrl);
  }

  private async send(session: ChatSession, upload: Upload): Promise<void> {
    if (upload.size > UPLOAD_LIMIT) {
      this.replace(session, upload, { ...upload, error: this.language.text('attTooBig') });
      return;
    }
    let current = upload;
    const answer = await this.server
      .upload<Uploaded>(upload.name, upload.file, (progress) => {
        const next = { ...current, progress };
        if (this.replace(session, current, next)) current = next;
      }, session.ghost)
      .catch((): Uploaded => ({}));
    if (!this.list(session)().includes(current)) return; // removed meanwhile
    if (!answer.path) {
      this.replace(session, current, { ...current, error: answer.error || this.language.text('attFailed') });
      return;
    }
    this.remove(session, current);
    this.drafts.addFiles(session, [{ path: answer.path, name: answer.name ?? upload.name, size: answer.size, sha: answer.sha }]);
  }

  /** Puts a changed copy in place of an upload; false when it is gone. A retried one is sent again. */
  private replace(session: ChatSession, old: Upload, next: Upload): boolean {
    const all = this.list(session)();
    const at = all.indexOf(old);
    if (at < 0) return false;
    this.list(session).set(all.map((one, n) => (n === at ? next : one)));
    if (old.error && !next.error) void this.send(session, next);
    return true;
  }

  private list(session: ChatSession): WritableSignal<Upload[]> {
    let list = this.lists.get(session);
    if (!list) {
      list = signal<Upload[]>([]);
      this.lists.set(session, list);
    }
    return list;
  }
}
