import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ToolStep } from '../tool-step';
import { ToolStepView } from './tool-step-view';

describe('ToolStepView', () => {
  let component: ToolStepView;
  let fixture: ComponentFixture<ToolStepView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ToolStepView],
    }).compileComponents();

    fixture = TestBed.createComponent(ToolStepView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('step', new ToolStep({ id: 'c1', name: 'read_file', args: { path: 'a.py' } }, null));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
