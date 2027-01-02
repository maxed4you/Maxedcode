import { TestBed } from '@angular/core/testing';
import { Desktop } from '../../desktop/desktop';
import { ServerApi } from '../../server/server-api';
import { OpenChats } from '../session/open-chats';
import { UPLOAD_LIMIT } from './constants/upload-limit';
import { Drafts } from './drafts';
import { Uploads } from './uploads';

describe('Uploads', () => {
  const upload = vi.fn();
  let path = '';

  /** A file that only says how big it is. */
  const fileOf = (size: number) => Object.defineProperty(new File([], 'big.zip'), 'size', { value: size });
  const session = () => TestBed.inject(OpenChats).current();
  const attached = () => TestBed.inject(Drafts).of(session())().files;

  beforeEach(() => {
    localStorage.clear();
    upload.mockReset().mockResolvedValue({ path: 'C:\\copy\\big.zip', name: 'big.zip', size: 5, sha: 'ab' });
    TestBed.configureTestingModule({
      providers: [
        { provide: ServerApi, useValue: { upload } },
        { provide: Desktop, useValue: { pathsOfFiles: () => [path] } },
      ],
    });
  });

  it('attaches a file too big to copy by its path', () => {
    path = 'C:\\big.zip';
    TestBed.inject(Uploads).start(session(), [fileOf(UPLOAD_LIMIT + 1)]);
    expect(upload).not.toHaveBeenCalled();
    expect(attached()).toEqual([{ path, name: 'big.zip', size: UPLOAD_LIMIT + 1 }]);
  });

  it('says why when the path is not known, and sends nothing', () => {
    path = '';
    const uploads = TestBed.inject(Uploads);
    uploads.start(session(), [fileOf(UPLOAD_LIMIT + 1)]);
    expect(upload).not.toHaveBeenCalled();
    expect(uploads.of(session())()[0].error).toBeTruthy();
  });

  it('copies any other file to the server', async () => {
    path = 'C:\\big.zip';
    TestBed.inject(Uploads).start(session(), [fileOf(UPLOAD_LIMIT)]);
    await vi.waitFor(() => expect(attached().map((file) => file.sha)).toEqual(['ab']));
  });
});
