import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FilesNote } from './files-note';

describe('FilesNote', () => {
  let component: FilesNote;
  let fixture: ComponentFixture<FilesNote>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FilesNote],
    }).compileComponents();

    fixture = TestBed.createComponent(FilesNote);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
