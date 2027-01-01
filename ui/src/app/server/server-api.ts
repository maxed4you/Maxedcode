import { Service } from '@angular/core';
import { ServerError } from './server-error';

/**
 * The local maxedcode server (agent/maxedcode/webapp/server.py): every request of the window goes through here.
 * The page and the server share one origin, so the paths are relative and the access cookie goes along by itself.
 */
@Service()
export class ServerApi {
  /** GET a JSON answer. */
  get<T>(path: string): Promise<T> {
    return this.send<T>(path, { method: 'GET' });
  }

  /** POST a JSON body, get a JSON answer. */
  post<T>(path: string, body: unknown): Promise<T> {
    return this.send<T>(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  }

  /**
   * POST (or GET without a body) an answer that comes as JSON lines (NDJSON): a turn, a terminal, a watch.
   * Each line is handed to `onLine` as it arrives; the promise ends with the stream. `stop` cancels it.
   */
  async readLines(
    path: string,
    body: unknown | null,
    onLine: (line: unknown) => void,
    stop?: AbortSignal,
  ): Promise<void> {
    const response = await fetch(path, {
      method: body === null ? 'GET' : 'POST',
      headers: body === null ? {} : { 'Content-Type': 'application/json' },
      body: body === null ? undefined : JSON.stringify(body),
      signal: stop,
    });
    if (!response.ok || !response.body) {
      throw new ServerError(response.status, await response.text());
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      rest += value;
      const lines = rest.split('\n');
      rest = lines.pop() ?? '';
      lines.filter((line) => line.trim()).forEach((line) => onLine(JSON.parse(line)));
    }
    if (rest.trim()) onLine(JSON.parse(rest));
  }

  /**
   * Sends a file's bytes (POST /api/upload): the server keeps it in the chat's uploads and answers where.
   * `onProgress` gets how much is sent, 0 to 100. (XMLHttpRequest: fetch cannot tell an upload's progress.)
   * `ghost`: the temporary chat it is for, its copy is deleted with it.
   */
  upload<T>(name: string, file: Blob, onProgress: (percent: number) => void, ghost = ''): Promise<T> {
    return new Promise((resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open('POST', '/api/upload');
      request.setRequestHeader('x-file-name', encodeURIComponent(name));
      if (ghost) request.setRequestHeader('x-ghost', ghost);
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
      };
      request.onerror = () => reject(new ServerError(0, 'upload failed'));
      request.onload = () => {
        try {
          resolve(JSON.parse(request.responseText) as T);
        } catch {
          reject(new ServerError(request.status, request.responseText));
        }
      };
      request.send(file);
    });
  }

  private async send<T>(path: string, init: RequestInit): Promise<T> {
    const response = await fetch(path, init);
    const text = await response.text();
    const data = text ? JSON.parse(text) : null;
    if (!response.ok) {
      throw new ServerError(response.status, (data && data.error) || text || response.statusText);
    }
    return data as T;
  }
}
