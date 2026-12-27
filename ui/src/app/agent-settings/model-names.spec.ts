import { contextLabel, shortModelName } from './model-names';

describe('shortModelName', () => {
  it('keeps the model, not its folder, publisher or file parts', () => {
    expect(shortModelName('C:\\models\\qwen\\Qwen3-8B-Q4_K_M.gguf')).toBe('Qwen3-8B-Q4_K_M');
    expect(shortModelName('unsloth/GLM-4.6-00001-of-00003')).toBe('GLM-4.6');
    expect(shortModelName('gpt-5')).toBe('gpt-5');
    expect(shortModelName('C:\\LocalModels\\models\\Mistral-5-Nano-Preview-MXFP4.basalt')).toBe('Mistral-5-Nano-Preview-MXFP4');
  });
});

describe('contextLabel', () => {
  it('counts a power of two in 1024s and a round number in 1000s', () => {
    expect(contextLabel(65536)).toBe('64K');
    expect(contextLabel(200000)).toBe('200K');
    expect(contextLabel(1048576)).toBe('1M');
  });
});
