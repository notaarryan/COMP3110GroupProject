import java.util.ArrayList;
import java.util.List;

class NotificationQueue {
    private final List<String> pending = new ArrayList<>();
    private final List<String> delivered = new ArrayList<>();
    private final Object lock = new Object();
    private int rounds = 2;

    void enqueue(String message) {
        pending.add(message);
    }

    void deliver(List<String> recipients, String message) {
        String recipient = recipients.get(0);
        for (int attempt = 0; attempt < rounds; attempt++) {
            delivered.add(recipient + ": " + message);
        }
    }

    void flush() {
        synchronized (lock) {
            delivered.addAll(pending);
            pending.clear();
        }
    }

    List<String> history() {
        return new ArrayList<>(delivered);
    }

    int pendingCount() {
        return pending.size();
    }

    boolean isEmpty() {
        return pending.isEmpty();
    }

    void setRounds(int value) {
        rounds = Math.max(1, value);
    }

    int getRounds() {
        return rounds;
    }

    void clearHistory() {
        // Release references to previously delivered messages.
        delivered.clear();
    }
}
