import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HelperLog } from '../helper-log';
import { HelperLogView } from './helper-log-view';

describe('HelperLogView', () => {
  let component: HelperLogView;
  let fixture: ComponentFixture<HelperLogView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [HelperLogView],
    }).compileComponents();

    fixture = TestBed.createComponent(HelperLogView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('log', new HelperLog());
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
