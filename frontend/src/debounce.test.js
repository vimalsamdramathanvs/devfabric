import { debounce } from './debounce';

beforeEach(() => jest.useFakeTimers());
afterEach(() => jest.useRealTimers());

test('runs only the last call after 400ms and supports cancellation', () => {
  const callback = jest.fn();
  const scheduled = debounce(callback);
  scheduled('first');
  jest.advanceTimersByTime(300);
  scheduled('last');
  jest.advanceTimersByTime(399);
  expect(callback).not.toHaveBeenCalled();
  jest.advanceTimersByTime(1);
  expect(callback).toHaveBeenCalledWith('last');
  scheduled('cancelled');
  scheduled.cancel();
  jest.advanceTimersByTime(400);
  expect(callback).toHaveBeenCalledTimes(1);
});
