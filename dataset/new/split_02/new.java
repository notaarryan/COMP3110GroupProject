package com.example.reports;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * Builds simple sales figures for a single region.
 */
public class SalesReport {

    private final List<Sale> sales = new ArrayList<>();
    private final String region;

    public SalesReport(String region) {
        this.region = region;
    }

    public void record(Sale sale) {
        sales.add(sale);
    }

    public double totalAmount() {
        double total = 0;
        for (Sale sale : sales) {
            if (!sale.refunded()) {
                total += sale.amount();
            }
        }
        return total;
    }

    public List<String> topProducts(int limit) {
        // Highest-grossing products first.
        return sales.stream()
                .filter(s -> s.region().equals(region))
                .collect(Collectors.groupingBy(Sale::product, Collectors.summingDouble(Sale::amount)))
                .entrySet()
                .stream()
                .sorted(Map.Entry.<String, Double>comparingByValue().reversed())
                .limit(limit)
                .map(Map.Entry::getKey)
                .collect(Collectors.toList());
    }

    public List<Sale> salesBetween(LocalDate from, LocalDate to) {
        List<Sale> result = new ArrayList<>();
        for (Sale sale : sales) {
            if (!sale.date().isBefore(from) && !sale.date().isAfter(to)) {
                result.add(sale);
            }
        }
        return result;
    }

    public int countLeadingRefunds() {
        int index = 0;
        while (index < sales.size() && (sales.get(index).amount() < 0
                || sales.get(index).refunded())) {
            index++;
        }
        return index;
    }

    public Sale summaryRow() {
        Sale summary = new Sale(
                "TOTAL-" + region, region, "ALL",
                totalAmount(), LocalDate.now(), false);
        return summary;
    }

    public record Sale(String id, String region, String product, double amount, LocalDate date, boolean refunded) {
    }
}
