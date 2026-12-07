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

    private final E[] elements;
    private int start;
    private int end;
    private boolean full;
    private final int maxElements;

    @SuppressWarnings("unchecked")
    public CircularFifoQueue(final int size) {
        if (size <= 0) {
            throw new IllegalArgumentException("The size must be greater than 0");
        }
        elements = (E[]) new Object[size];
        maxElements = elements.length;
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
        elements[end] = element;
        end = increment(end);
        if (end == start) {
            full = true;
        }
        return true;
    }

    public E get(final int index) {
        final int sz = size();
        if (index < 0 || index >= sz) {
            throw new NoSuchElementException(
                String.format("The specified index %1$d is outside the available range [0, %2$d)", index, sz));
        }
        final int idx = (start + index) % maxElements;
        return elements[idx];
    }

    public E peek() {
        if (isEmpty()) {
            return null;
        }
        return elements[start];
    }

    public E peekLast() {
        if (isEmpty()) {
            return null;
        }
        return elements[decrement(end)];
    }

    public E remove() {
        if (isEmpty()) {
            throw new NoSuchElementException("queue is empty");
        }
        final E element = elements[start];
        if (null != element) {
            elements[start] = null;
            start = increment(start);
            full = false;
        }
        return element;
    }

    // Index arithmetic wraps around at maxElements.
    private int increment(int index) {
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
