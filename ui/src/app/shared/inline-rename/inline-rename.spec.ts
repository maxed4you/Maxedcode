import { ComponentFixture, TestBed } from '@angular/core/testing';
import { InlineRename } from './inline-rename';

describe('InlineRename', () => {
  let component: InlineRename;
  let fixture: ComponentFixture<InlineRename>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [InlineRename],
    }).compileComponents();

    fixture = TestBed.createComponent(InlineRename);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
