import { TextDecoder, TextEncoder } from 'util';
import { readEventStream } from './readEventStream';

test('reads events split across byte and frame boundaries', async () => {
  const originalDecoder = global.TextDecoder;
  global.TextDecoder = TextDecoder;
  const bytes = new TextEncoder().encode(
    'event: delta\ndata: {"text":"hé"}\n\nevent: result\ndata: {"analysis":"hé"}\n\n'
  );
  const chunks = [bytes.slice(0, 29), bytes.slice(29, 30), bytes.slice(30)];
  const reader = {
    read: jest.fn(async () => chunks.length ? { value: chunks.shift(), done: false } : { done: true }),
    cancel: jest.fn(async () => {}),
    releaseLock: jest.fn(),
  };
  const onEvent = jest.fn();
  try {
    await readEventStream({ body: { getReader: () => reader } }, onEvent);
    expect(onEvent.mock.calls).toEqual([
      ['delta', { text: 'hé' }],
      ['result', { analysis: 'hé' }],
    ]);
    expect(reader.releaseLock).toHaveBeenCalled();
  } finally {
    global.TextDecoder = originalDecoder;
  }
});
