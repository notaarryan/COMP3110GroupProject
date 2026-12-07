package com.example.net;

/**
 * Counts the traffic served by one endpoint.
 */
public class TrafficMeter {

    private final String endpoint;
    private long totalBytes;
    private long requests;
    private Integer largest;
    private int failures;

    public TrafficMeter(String endpoint) {
        this.endpoint = endpoint;
    }

    public void record(int bytes, boolean ok) {
        if (bytes < 0) {
            throw new IllegalArgumentException("negative size: " + bytes);
        }
        requests++;
        totalBytes += bytes;
        if (largest == null || bytes > largest) {
            largest = bytes;
        }
        if (!ok) {
            failures++;
        }
    }

    public long totalBytes() {
        return totalBytes;
    }

    public long averageBytes() {
        if (requests == 0) {
            return 0;
        }
        return totalBytes / requests;
    }

    public int largestResponse() {
        return largest == null ? 0 : largest;
    }

    public double failureRate() {
        if (requests == 0) {
            return 0.0;
        }
        return (double) failures / requests;
    }

    public String describe() {
        long kilobytes = totalBytes / 1024;
        return endpoint + ": " + requests + " requests, " + kilobytes + " KB";
    }

    public void reset() {
        totalBytes = 0;
        requests = 0;
        largest = null;
        failures = 0;
        System.out.println("meter reset for " + endpoint);
    }
}
