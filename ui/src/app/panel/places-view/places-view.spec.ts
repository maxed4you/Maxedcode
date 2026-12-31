import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { ExplorerState } from '../file-explorer/explorer-state';
import { PlacesView } from './places-view';

describe('PlacesView', () => {
  let fixture: ComponentFixture<PlacesView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PlacesView],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: { fsFree: '{free} free of {total}', 'unit.gb': 'GB' }, languages: [] },
          '/api/places': {
            drives: [
              { path: 'C:\\', label: 'OS', free: 5e9, total: 100e9 },
              { path: 'Z:\\', label: '', free: null, total: null },
            ],
            folders: [{ key: 'desktop', path: 'C:\\Users\\me\\Desktop' }],
          },
        }),
      ],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    fixture = TestBed.createComponent(PlacesView);
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('lists the drives with their room, and a click goes to one', () => {
    const page: HTMLElement = fixture.nativeElement;
    const rows = [...page.querySelectorAll<HTMLElement>('.place')];
    expect(rows[0].textContent).toContain('OS (C:)');
    expect(rows[0].textContent).toContain('5 GB free of 100 GB');
    expect(rows[0].querySelector('.meter')?.classList).toContain('full');
    expect(rows[1].textContent).toContain('(Z:)');
    expect(rows[1].querySelector('.meter')).toBeNull();
    rows[1].click();
    expect(TestBed.inject(ExplorerState).folder()).toBe('Z:\\');
  });
});
