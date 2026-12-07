import java.util.ArrayList;
import java.util.List;

class AuditBuffer {
    private final List<String> entries = new ArrayList<>();
    private final List<String> failures = new ArrayList<>();
    private boolean enabled = true;
    private int limit = 200;

    void append(String event) {
        if (enabled && !isFull()) {
            entries.add(event.trim());
        }
    }

    void appendChecked(String event) {
        append(event);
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
        entries.clear();
        // Begin the next audit batch without stale failures.
        failures.clear();
    }
}
