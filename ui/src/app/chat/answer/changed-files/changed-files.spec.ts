import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChangedFiles } from './changed-files';

describe('ChangedFiles', () => {
  let component: ChangedFiles;
  let fixture: ComponentFixture<ChangedFiles>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChangedFiles],
    }).compileComponents();

    fixture = TestBed.createComponent(ChangedFiles);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('files', [{ path: 'C:\\work\\a.py', added: 2, removed: 1 }]);
    await fixture.whenStable();
  });

  it('shows each file with its path and changed lines', () => {
    const row: HTMLElement = fixture.nativeElement.querySelector('.changed-row');
    expect(row.querySelector('.n')?.textContent).toBe('a.py');
    expect(row.querySelector('.p')?.textContent).toBe('C:\\work\\a.py');
    expect(row.textContent).toContain('+2');
  });

  it('does not say a bare file name twice', async () => {
    fixture.componentRef.setInput('files', [{ path: 'a.py', added: 1, removed: 0 }]);
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('.p')).toBeNull();
    expect(component).toBeTruthy();
  });
});
