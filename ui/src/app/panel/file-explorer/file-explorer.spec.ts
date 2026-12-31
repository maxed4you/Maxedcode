import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { fakeServer } from '../../server/fake-server';
import { Drafts } from '../../chat/composer/drafts';
import { OpenChats } from '../../chat/session/open-chats';
import { FileExplorer } from './file-explorer';

describe('FileExplorer', () => {
  let fixture: ComponentFixture<FileExplorer>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FileExplorer],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: {}, languages: [] },
          '/api/pty-list': [],
          '/api/places': { drives: [{ path: 'D:\\', label: 'Data', free: 1e9, total: 2e9 }], folders: [] },
          '/api/ls': {
            items: [
              { name: 'src', path: 'C:\\work\\src', dir: true, size: 0, mtime: 0 },
              { name: 'readme.md', path: 'C:\\work\\readme.md', dir: false, size: 120, mtime: 0 },
            ],
          },
        }),
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(FileExplorer);
    fixture.componentRef.setInput('root', 'C:\\work');
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('shows the folder path and its rows, folders first', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect([...page.querySelectorAll('.crumb')].map((crumb) => crumb.textContent)).toEqual(['C:\\', 'work']);
    expect([...page.querySelectorAll('.row .name')].map((name) => name.textContent)).toEqual(['src', 'readme.md']);
    expect(page.querySelector('.foot')?.textContent).toContain('2');
  });

  it('goes above the drive to the other drives, and tells its tab where it is', async () => {
    const page: HTMLElement = fixture.nativeElement;
    const moved: string[] = [];
    fixture.componentInstance.moved.subscribe((folder) => moved.push(folder));
    const up = page.querySelectorAll<HTMLButtonElement>('.bar .icon-btn')[2];
    for (let n = 0; n < 2; n++) {
      up.click();
      await fixture.whenStable();
    }
    await settled();
    await fixture.whenStable();
    expect(up.disabled).toBe(true);
    page.querySelector<HTMLElement>('.place')!.click();
    await fixture.whenStable();
    expect(moved).toEqual(['C:\\', '', 'D:\\']);
  });

  it('puts a row into the message with its button', () => {
    const page: HTMLElement = fixture.nativeElement;
    page.querySelectorAll<HTMLElement>('.to-chat')[1].click();
    const draft = TestBed.inject(Drafts).of(TestBed.inject(OpenChats).current())();
    expect(draft.files.map((file) => file.path)).toEqual(['C:\\work\\readme.md']);
  });
});
