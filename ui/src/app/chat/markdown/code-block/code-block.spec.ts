import { ComponentFixture, TestBed } from '@angular/core/testing';
import { CodeBlockView } from './code-block';

describe('CodeBlockView', () => {
  let component: CodeBlockView;
  let fixture: ComponentFixture<CodeBlockView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CodeBlockView],
    }).compileComponents();

    fixture = TestBed.createComponent(CodeBlockView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('block', { kind: 'code', name: 'Python', code: 'print(1)', pieces: [{ text: 'print(1)', kind: '' }], command: false });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
