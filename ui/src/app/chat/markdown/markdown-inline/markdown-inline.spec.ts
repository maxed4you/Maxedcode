import { ComponentFixture, TestBed } from '@angular/core/testing';
import { parseInline } from '../markdown';
import { MarkdownInline } from './markdown-inline';

describe('MarkdownInline', () => {
  let component: MarkdownInline;
  let fixture: ComponentFixture<MarkdownInline>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [MarkdownInline],
    }).compileComponents();

    fixture = TestBed.createComponent(MarkdownInline);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('content', parseInline('Some **bold** text'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
