import { ComponentFixture, TestBed } from '@angular/core/testing';
import { PanelStart } from './panel-start';

describe('PanelStart', () => {
  let component: PanelStart;
  let fixture: ComponentFixture<PanelStart>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PanelStart],
    }).compileComponents();

    fixture = TestBed.createComponent(PanelStart);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
