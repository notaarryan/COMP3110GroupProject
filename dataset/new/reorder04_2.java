final class RetryPolicy {
    private static final int DEFAULT_RETRIES = 4;
    private static final int DEFAULT_JITTER_PERCENT = 15;
    private static final int DEFAULT_INITIAL_MILLIS = 100;
    private static final int DEFAULT_LIMIT_MILLIS = 10_000;

    private final int maxMillis;
    private final int retries;
    private final int initialMillis;
    private final int jitterPercent;

    static RetryPolicy defaults() {
        return new RetryPolicy(DEFAULT_RETRIES, DEFAULT_INITIAL_MILLIS,
            DEFAULT_LIMIT_MILLIS, DEFAULT_JITTER_PERCENT);
    }

    RetryPolicy(int retries, int initialMillis, int maxMillis, int jitterPercent) {
        if (retries < 0 || initialMillis < 1 || maxMillis < initialMillis) {
            throw new IllegalArgumentException("invalid retry limits");
        }
        if (jitterPercent < 0 || jitterPercent > 100) {
            throw new IllegalArgumentException("jitter must be between 0 and 100 percent");
        }
        this.retries = retries;
        this.initialMillis = initialMillis;
        this.maxMillis = maxMillis;
        this.jitterPercent = jitterPercent;
    }

    boolean canRetry(int failures) {
        return failures >= 0 && failures < retries;
    }

    long delayMillis(int failures) {
        // Bound the shift before converting the base delay to long.
        int shift = Math.max(0, Math.min(30, failures));
        long delay = (long) initialMillis << shift;
        return Math.min(maxMillis, delay);
    }

    long maxJitterMillis(int failures) {
        return delayMillis(failures) * jitterPercent / 100;
    }
}
