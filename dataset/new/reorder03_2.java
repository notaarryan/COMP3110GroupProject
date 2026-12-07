import java.util.ArrayDeque;
import java.util.Deque;

final class SensorWindow {
    private final Deque<Integer> readings = new ArrayDeque<>();
    private final int capacity;
    private long total;

    void clear() {
        readings.clear();
        total = 0;
    }

    SensorWindow(int capacity) {
        if (capacity < 1) {
            throw new IllegalArgumentException("capacity must be positive");
        }
        this.capacity = capacity;
    }

    double average() {
        // An empty sample is not a zero-valued average.
        if (readings.isEmpty()) {
            throw new IllegalStateException("no readings recorded");
        }
        return (double) total / readings.size();
    }

    void record(int reading) {
        if (readings.size() == capacity) {
            total -= readings.removeFirst();
        }
        readings.addLast(reading);
        total += reading;
    }

    int size() {
        return readings.size();
    }

    boolean isFull() {
        return readings.size() == capacity;
    }
}
