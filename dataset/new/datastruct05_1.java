package com.example.billing;

import java.util.List;
import java.util.Locale;

/**
 * Turns invoice data into plain text and CSV.
 */
public class InvoiceFormatter {

    private static final String RULE = "------------------------------";
    private final String company;

    public InvoiceFormatter(String company) {
        this.company = company;
    }

    public String header(String customer, int number) {
        String text = company + "\n";
        text += "Invoice #" + number + "\n";
        text += "Bill to: " + customer + "\n";
        return text;
    }

    public String body(List<String> items, List<Double> prices) {
        if (items.size() != prices.size()) {
            throw new IllegalArgumentException("items and prices differ in length");
        }
        String rows = "";
        for (int i = 0; i < items.size(); i++) {
            String price = String.format(Locale.ROOT, "%.2f", prices.get(i));
            rows += items.get(i) + "  " + price + "\n";
        }
        return rows;
    }

    public double total(List<Double> prices) {
        double sum = 0.0;
        for (double price : prices) {
            sum += price;
        }
        System.out.println("total=" + sum);
        return sum;
    }

    public String csvLine(List<String> fields) {
        String line = "";
        for (String field : fields) {
            if (!line.isEmpty()) {
                line += ",";
            }
            line += field.replace(",", " ");
        }
        return line;
    }

    public String render(String customer, int number, List<String> items, List<Double> prices) {
        return header(customer, number)
                + RULE + "\n"
                + body(items, prices)
                + RULE + "\n"
                + "Total: " + total(prices);
    }
}
