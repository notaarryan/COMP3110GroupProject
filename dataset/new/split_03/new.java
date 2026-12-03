package com.example.http;

import java.net.URI;
import java.net.http.HttpRequest;
import java.time.Duration;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;

/**
 * Creates pre-configured HTTP requests for a single API.
 */
public class RequestFactory {

    private static final int[] RETRYABLE_STATUS_CODES = {
            408, 425, 429, 500, 502, 503,
            504, 507, 509, 520, 521, 522, 524};
    private static final Duration DEFAULT_TIMEOUT = Duration.ofSeconds(30);

    private final String baseUrl;
    private final String apiKey;
    private final Map<String, String> defaultHeaders = new HashMap<>();

    public RequestFactory(String baseUrl, String apiKey,
                          Map<String, String> extraHeaders, boolean acceptJson) {
        this.baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.apiKey = apiKey;
        defaultHeaders.putAll(extraHeaders);
        if (acceptJson) {
            defaultHeaders.put("Accept", "application/json");
        }
    }

    public HttpRequest get(String path) {
        HttpRequest.Builder builder = HttpRequest.newBuilder()
                .uri(URI.create(baseUrl + path))
                .timeout(DEFAULT_TIMEOUT)
                .header("Authorization", "Bearer " + apiKey)
                .GET();
        applyDefaultHeaders(builder);
        return builder.build();
    }

    public HttpRequest postJson(String path, String json) {
        HttpRequest.Builder builder = HttpRequest.newBuilder()
                .uri(URI.create(baseUrl + path))
                .timeout(DEFAULT_TIMEOUT)
                .header("Authorization", "Bearer " + apiKey)
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json));
        applyDefaultHeaders(builder);
        return builder.build();
    }

    private void applyDefaultHeaders(HttpRequest.Builder builder) {
        for (Map.Entry<String, String> header : defaultHeaders.entrySet()) {
            builder.header(header.getKey(), header.getValue());
        }
    }

    public static boolean isRetryable(int statusCode) {
        return Arrays.stream(RETRYABLE_STATUS_CODES).anyMatch(code -> code == statusCode);
    }

    public static Duration backoffFor(int attempt) {
        long millis = (long) Math.min(30_000, 250 * Math.pow(2, attempt));
        return Duration.ofMillis(millis);
    }
}
