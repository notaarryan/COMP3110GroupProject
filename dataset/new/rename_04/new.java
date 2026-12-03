package org.example.mutable;

/**
 * A mutable int wrapper.
 *
 * Adapted from Apache Commons Lang 3, org.apache.commons.lang3.mutable.MutableInt
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public class MutableCounter extends Number implements Comparable<MutableCounter> {

    private static final long serialVersionUID = 512176391864L;

    private int value;

    public MutableCounter() {
    }

    public MutableCounter(final int value) {
        this.value = value;
    }

    public MutableCounter(final Number value) {
        this.value = value.intValue();
    }

    public MutableCounter(final String value) {
        this.value = Integer.parseInt(value);
    }

    public Integer getValue() {
        return Integer.valueOf(this.value);
    }

    public void setValue(final int value) {
        this.value = value;
    }

    // Used as a counter, so the counting operations come first.
    public void increment() {
        value++;
    }

    public int getAndIncrement() {
        final int last = value;
        value++;
        return last;
    }

    public int incrementAndGet() {
        value++;
        return value;
    }

    public void decrement() {
        value--;
    }

    public void add(final int delta) {
        this.value += delta;
    }

    public int addAndGet(final int delta) {
        this.value += delta;
        return value;
    }

    public void subtract(final int delta) {
        this.value -= delta;
    }

    @Override
    public int intValue() {
        return value;
    }

    @Override
    public long longValue() {
        return value;
    }

    @Override
    public float floatValue() {
        return value;
    }

    @Override
    public double doubleValue() {
        return value;
    }

    @Override
    public boolean equals(final Object obj) {
        if (obj instanceof MutableCounter) {
            return value == ((MutableCounter) obj).intValue();
        }
        return false;
    }

    @Override
    public int hashCode() {
        return value;
    }

    @Override
    public int compareTo(final MutableCounter other) {
        return Integer.compare(this.value, other.value);
    }

    @Override
    public String toString() {
        return Integer.toString(value);
    }
}
