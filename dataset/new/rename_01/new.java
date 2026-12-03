package org.example.time;

import java.util.concurrent.TimeUnit;

/**
 * Simple stopwatch for timing operations.
 *
 * Adapted from Apache Commons Lang 3, org.apache.commons.lang3.time.StopWatch
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public class StopWatch {

    private enum State { UNSTARTED, RUNNING, STOPPED, SUSPENDED }

    private State runningState = State.UNSTARTED;
    private long startNanos;
    private long stopTime;
    private long splitTime;
    private boolean splitTaken;

    public static StopWatch createStarted() {
        final StopWatch watch = new StopWatch();
        watch.start();
        return watch;
    }

    public void start() {
        if (runningState == State.STOPPED) {
            throw new IllegalStateException("Stopwatch must be reset before being restarted.");
        }
        if (runningState != State.UNSTARTED) {
            throw new IllegalStateException("Stopwatch already started. Call reset() first.");
        }
        startNanos = System.nanoTime();
        runningState = State.RUNNING;
    }

    public void stop() {
        if (runningState != State.RUNNING && runningState != State.SUSPENDED) {
            throw new IllegalStateException("Stopwatch is not running.");
        }
        if (runningState == State.RUNNING) {
            stopTime = System.nanoTime();
        }
        runningState = State.STOPPED;
    }

    public void reset() {
        runningState = State.UNSTARTED;
        splitTaken = false;
        stopTime = 0;
    }

    public void split() {
        if (runningState != State.RUNNING) {
            throw new IllegalStateException("Stopwatch is not running.");
        }
        splitTime = System.nanoTime();
        splitTaken = true;
    }

    public void suspend() {
        if (runningState != State.RUNNING) {
            throw new IllegalStateException("Stopwatch must be running to suspend.");
        }
        stopTime = System.nanoTime();
        runningState = State.SUSPENDED;
    }

    public void resume() {
        if (runningState != State.SUSPENDED) {
            throw new IllegalStateException("Stopwatch must be suspended to resume.");
        }
        startNanos += System.nanoTime() - stopTime;
        runningState = State.RUNNING;
    }

    public long getNanoTime() {
        if (runningState == State.STOPPED || runningState == State.SUSPENDED) {
            return stopTime - startNanos;
        }
        if (runningState == State.UNSTARTED) {
            return 0;
        }
        return System.nanoTime() - startNanos;
    }

    public long getTime() {
        return getTime(TimeUnit.MILLISECONDS);
    }

    public long getTime(final TimeUnit unit) {
        return unit.convert(getNanoTime(), TimeUnit.NANOSECONDS);
    }

    public long getSplitNanoTime() {
        if (!splitTaken) {
            throw new IllegalStateException("Stopwatch must be split to get the split time.");
        }
        return splitTime - startNanos;
    }

    public boolean isStarted() {
        return runningState == State.RUNNING || runningState == State.SUSPENDED;
    }

    @Override
    public String toString() {
        final long elapsed = getTime();
        return isStarted() ? "running: " + elapsed + "ms" : elapsed + "ms";
    }
}
