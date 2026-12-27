import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { fakeServer } from '../../server/fake-server';
import { ExplorerState } from '../file-explorer/explorer-state';
import { FileLevel } from './file-level';

describe('FileLevel', () => {
  let fixture: ComponentFixture<FileLevel>;
  let state: ExplorerState;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FileLevel],
      providers: [
        ExplorerState,
        fakeServer({
          '/api/texts': { lang: 'en', texts: {}, languages: [] },
          '/api/ls': {
            items: [
              { name: 'app.ts', path: 'C:\\work\\app.ts', dir: false, size: 2048, mtime: 0 },
              { name: 'main.ts', path: 'C:\\work\\main.ts', dir: false, size: 10, mtime: 0 },
            ],
          },
        }),
      ],
    }).compileComponents();
    state = TestBed.inject(ExplorerState);
    fixture = TestBed.createComponent(FileLevel);
    fixture.componentRef.setInput('folder', 'C:\\work');
    fixture.componentRef.setInput('depth', 0);
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('lists the folder with sizes', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect([...page.querySelectorAll('.name')].map((name) => name.textContent)).toEqual(['app.ts', 'main.ts']);
    expect(page.querySelector('.size')?.textContent).toContain('2');
  });

  it('shows only the rows the filter matches', async () => {
    state.filter.set('main');
    await fixture.whenStable();
    expect([...fixture.nativeElement.querySelectorAll('.name')].map((name: Element) => name.textContent)).toEqual(['main.ts']);
  });
});
