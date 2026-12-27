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

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
