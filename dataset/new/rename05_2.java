package org.example.queue;

import java.util.NoSuchElementException;

/**
 * A first-in first-out queue with a fixed size that replaces its oldest
 * element when full.
 *
 * Adapted from Apache Commons Collections 4,
 * org.apache.commons.collections4.queue.CircularFifoQueue
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public class CircularFifoQueue<E> {

    private final E[] buffer;
    /** Index of the oldest element; remove() reads from here. */
    private int start;
    private int end;
    private boolean full;
    private final int maxElements;

    @SuppressWarnings("unchecked")
    public CircularFifoQueue(final int size) {
        if (size <= 0) {
            throw new IllegalArgumentException("The size must be greater than 0");
        }
        buffer = (E[]) new Object[size];
        maxElements = buffer.length;
    }

    public int size() {
        int size = 0;
        if (end < start) {
            size = maxElements - start + end;
        } else if (end == start) {
            size = full ? maxElements : 0;
        } else {
            size = end - start;
        }
        return size;
    }

    public boolean isEmpty() {
        return size() == 0;
    }

    public boolean isAtFullCapacity() {
        return size() == maxElements;
    }

    public boolean add(final E element) {
        if (null == element) {
            throw new NullPointerException("Attempted to add null object to queue");
        }
        if (isAtFullCapacity()) {
            remove();
        }
        buffer[end] = element;
        end = nextIndex(end);
        if (end == start) {
            full = true;
        }
        return true;
    }

    public E get(final int index) {
        final int count = size();
        if (index < 0 || index >= count) {
            throw new NoSuchElementException(
                String.format("The specified index %1$d is outside the available range [0, %2$d)", index, count));
        }
        final int idx = (start + index) % maxElements;
        return buffer[idx];
    }

    public E peek() {
        if (isEmpty()) {
            return null;
        }
        return buffer[start];
    }

    public E peekLast() {
        if (isEmpty()) {
            return null;
        }
        return buffer[decrement(end)];
    }

    public E remove() {
        if (isEmpty()) {
            throw new NoSuchElementException("Cannot remove from an empty queue");
        }
        final E element = buffer[start];
        if (null != element) {
            buffer[start] = null;
            start = nextIndex(start);
            full = false;
        }
        return element;
    }

    private int nextIndex(int index) {
        index++;
        if (index >= maxElements) {
            index = 0;
        }
        return index;
    }

    private int decrement(int index) {
        index--;
        if (index < 0) {
            index = maxElements - 1;
        }
        return index;
    }
}
