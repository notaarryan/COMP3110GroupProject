package com.example.store;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Stock levels and prices for a small shop.
 */
public class Inventory {

    private final Map<String, Integer> stock = new HashMap<>();
    private final Map<String, Double> prices = new HashMap<>();
    private final int lowStockLevel;

    public Inventory(int lowStockLevel) {
        this.lowStockLevel = lowStockLevel;
    }

    public void receive(String sku, int amount, double unitPrice) {
        if (amount <= 0) {
            throw new IllegalArgumentException("amount must be positive");
        }
        stock.merge(sku, amount, Integer::sum);
        prices.put(sku, unitPrice);
    }

    public boolean sell(String sku, int amount) {
        int available = stock.getOrDefault(sku, 0);
        if (amount > available) {
            return false;
        }
        stock.put(sku, available - amount);
        return true;
    }

    public List<String> lowStock() {
        List<String> result = new ArrayList<>();
        for (Map.Entry<String, Integer> entry : stock.entrySet()) {
            if (entry.getValue() < lowStockLevel) {
                result.add(entry.getKey());
            }
        }
        return result;
    }

    public List<String> skus() {
        List<String> names = new ArrayList<>(stock.keySet());
        Collections.sort(names);
        return names;
    }

    public String firstSku() {
        return stock.isEmpty() ? null : skus().get(0);
    }

    public double totalValue() {
        double total = 0.0;
        for (String sku : stock.keySet()) {
            total += stock.get(sku) * prices.getOrDefault(sku, 0.0);
        }
        return total;
    }

    public int size() {
        return stock.size();
    }
}
