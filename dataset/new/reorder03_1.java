import java.util.ArrayDeque;
import java.util.Deque;

final class SensorWindow {
    private final Deque<Integer> readings = new ArrayDeque<>();
    private final int capacity;
    private long total;

    SensorWindow(int capacity) {
        if (capacity < 1) {
            throw new IllegalArgumentException("capacity must be positive");
        }
        this.capacity = capacity;
    }

    void record(int reading) {
        if (readings.size() == capacity) {
            total -= readings.removeFirst();
        }
        readings.addLast(reading);
        total += reading;
    }

    double average() {
        if (readings.isEmpty()) {
            throw new IllegalStateException("no readings recorded");
        }
        return (double) total / readings.size();
    }

    int size() {
        return readings.size();
    }

    void clear() {
        readings.clear();
        total = 0;
    }

    boolean isFull() {
        return readings.size() == capacity;
    }
}
