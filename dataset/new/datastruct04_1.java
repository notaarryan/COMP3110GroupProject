package com.example.net;

/**
 * Counts the traffic served by one endpoint.
 */
public class TrafficMeter {

    private final String endpoint;
    private int totalBytes;
    private int requests;
    private int largest;
    private int failures;

    public TrafficMeter(String endpoint) {
        this.endpoint = endpoint;
    }

    public void record(int bytes, boolean ok) {
        if (bytes < 0) {
            throw new IllegalArgumentException("negative size");
        }
        requests++;
        totalBytes += bytes;
        if (bytes > largest) {
            largest = bytes;
        }
        if (!ok) {
            failures++;
        }
    }

    public int totalBytes() {
        return totalBytes;
    }

    public int averageBytes() {
        if (requests == 0) {
            return 0;
        }
        return totalBytes / requests;
    }

    public int largestResponse() {
        return largest;
    }

    public double failureRate() {
        if (requests == 0) {
            return 0.0;
        }
        return (double) failures / requests;
    }

    public String describe() {
        int kilobytes = totalBytes / 1024;
        return endpoint + ": " + requests + " requests, " + kilobytes + " KB";
    }

    public void reset() {
        totalBytes = 0;
        requests = 0;
        largest = 0;
        failures = 0;
    }
}
