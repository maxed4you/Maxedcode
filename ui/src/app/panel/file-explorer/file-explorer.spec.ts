import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { fakeServer } from '../../server/fake-server';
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
});
