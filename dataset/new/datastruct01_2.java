package com.example.jobs;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.LinkedList;
import java.util.List;
import java.util.Set;

/**
 * First in, first out queue of background tasks.
 */
public class TaskQueue {

    private static final int MAX_PENDING = 100;

    private final LinkedList<String> pending = new LinkedList<>();
    private final Set<String> completed = new LinkedHashSet<>();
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
        String next = pending.removeFirst();
        return next;
    }

    public String peekNext() {
        return pending.peekFirst();
    }

    public void markDone(String taskId) {
        if (completed.add(taskId)) {
            pending.remove(taskId);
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
