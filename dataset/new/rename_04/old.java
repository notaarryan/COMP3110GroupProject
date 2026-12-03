package org.example.mutable;

/**
 * A mutable int wrapper.
 *
 * Adapted from Apache Commons Lang 3, org.apache.commons.lang3.mutable.MutableInt
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public class MutableInt extends Number implements Comparable<MutableInt> {

    private static final long serialVersionUID = 512176391864L;

    private int value;

    public MutableInt() {
    }

    public MutableInt(final int value) {
        this.value = value;
    }

    public MutableInt(final Number value) {
        this.value = value.intValue();
    }

    public MutableInt(final String value) {
        this.value = Integer.parseInt(value);
    }

    public Integer getValue() {
        return Integer.valueOf(this.value);
    }

    public void setValue(final int value) {
        this.value = value;
    }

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

    public void add(final int operand) {
        this.value += operand;
    }

    public int addAndGet(final int operand) {
        this.value += operand;
        return value;
    }

    public void subtract(final int operand) {
        this.value -= operand;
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
        if (obj instanceof MutableInt) {
            return value == ((MutableInt) obj).intValue();
        }
        return false;
    }

    @Override
    public int hashCode() {
        return value;
    }

    @Override
    public int compareTo(final MutableInt other) {
        return Integer.compare(this.value, other.value);
    }

    @Override
    public String toString() {
        return String.valueOf(value);
    }
}
