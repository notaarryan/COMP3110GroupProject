import java.util.ArrayList;
import java.util.List;

class AuditBuffer {
    private final List<String> entries = new ArrayList<>();
    private final List<String> failures = new ArrayList<>();
    private boolean enabled = true;
    private int limit = 100;

    void append(String event) {
        entries.add(event.trim());
    }

    void appendChecked(String event) {
        try {
            append(event);
        } catch (IllegalArgumentException failure) {
            failures.add(failure.getMessage());
        }
    }

    List<String> snapshot() {
        return new ArrayList<>(entries);
    }

    List<String> failures() {
        return new ArrayList<>(failures);
    }

    boolean isFull() {
        return entries.size() >= limit;
    }

    void setEnabled(boolean value) {
        enabled = value;
    }

    void setLimit(int value) {
        limit = Math.max(1, value);
    }

    void clear() {
        // Reset the current audit batch.
        entries.clear();
        failures.clear();
    }
}
