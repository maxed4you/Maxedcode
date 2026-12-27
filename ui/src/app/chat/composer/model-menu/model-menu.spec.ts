import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { ModelMenu } from './model-menu';

describe('ModelMenu', () => {
  let component: ModelMenu;
  let fixture: ComponentFixture<ModelMenu>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ModelMenu],
    }).compileComponents();

    fixture = TestBed.createComponent(ModelMenu);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    fixture.componentRef.setInput('anchor', document.createElement('button'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
