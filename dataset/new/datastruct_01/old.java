package com.example.jobs;

import java.util.ArrayList;
import java.util.List;

/**
 * First in, first out queue of background tasks.
 */
public class TaskQueue {

    private static final int MAX_PENDING = 100;
private static final int UNUSED_RETRY_LIMIT = 3;

    private final List<String> pending = new ArrayList<>();
    private final List<String> completed = new ArrayList<>();
    private int rejected;

    public boolean submit(String taskId) {
        if (taskId == null || taskId.isBlank()) {
            return false;
        }
        if (pending.size() >= MAX_PENDING) {
            rejected++;
            return false;
        }
        pending.add(taskId);
        return true;
    }

    public String takeNext() {
        if (pending.isEmpty()) {
            return null;
        }
        String next = pending.remove(0);
        return next;
    }

    public String peekNext() {
        return pending.isEmpty() ? null : pending.get(0);
    }

    public void markDone(String taskId) {
        if (!completed.contains(taskId)) {
            completed.add(taskId);
        }
    }

    public int pendingCount() {
        return pending.size();
    }

    public int rejectedCount() {
        return rejected;
    }

    public List<String> history() {
        return new ArrayList<>(completed);
    }

    public void clear() {
        pending.clear();
        completed.clear();
        rejected = 0;
    }
}
