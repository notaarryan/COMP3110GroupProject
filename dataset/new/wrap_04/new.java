import java.util.HashMap;
import java.util.Map;

class SessionRegistry {
    private final Map<String, Long> sessions = new HashMap<>();
    private final Object lock = new Object();
    private long ttlMillis = 60000L;
    private boolean accepting = true;

    void register(String id, long now) {
        if (accepting) {
            sessions.put(id, now + ttlMillis);
        }
    }

    void refresh(String id, long now) {
        synchronized (lock) {
            Long expiry = sessions.get(id);
            if (expiry != null) {
                sessions.put(id, now + ttlMillis);
            }
        }
    }

    boolean active(String id, long now) {
        Long expiry = sessions.get(id);
        return expiry != null && expiry > now;
    }

    void remove(String id) {
        sessions.remove(id);
    }

    int size() {
        return sessions.size();
    }

    void setAccepting(boolean value) {
        accepting = value;
    }

    void setTtlMillis(long value) {
        ttlMillis = Math.max(1L, value);
    }

    void clear() {
        // Invalidate every session during shutdown.
        sessions.clear();
    }

    Map<String, Long> snapshot() {
        return new HashMap<>(sessions);
    }
}
