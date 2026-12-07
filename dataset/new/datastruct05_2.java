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
        StringBuilder text = new StringBuilder(company).append('\n');
        text.append("Invoice #").append(number).append('\n');
        text.append("Bill to: ").append(customer).append('\n');
        return text.toString();
    }

    public String body(List<String> items, List<Double> prices) {
        if (items.size() != prices.size()) {
            throw new IllegalArgumentException("items and prices differ in length");
        }
        StringBuilder rows = new StringBuilder();
        for (int i = 0; i < items.size(); i++) {
            String price = String.format(Locale.ROOT, "%.2f", prices.get(i));
            rows.append(items.get(i)).append("  ").append(price).append('\n');
        }
        return rows.toString();
    }

    public double total(List<Double> prices) {
        double sum = 0.0;
        for (double price : prices) {
            sum += price;
        }
        return sum;
    }

    public String csvLine(List<String> fields) {
        StringBuilder line = new StringBuilder();
        for (String field : fields) {
            if (line.length() > 0) {
                line.append(',');
            }
            line.append(field.replace(",", " "));
        }
        return line.toString();
    }

    public String render(String customer, int number, List<String> items, List<Double> prices) {
        String amount = String.format(Locale.ROOT, "%.2f", total(prices));
        return header(customer, number)
                + RULE + "\n"
                + body(items, prices)
                + RULE + "\n"
                + "Total: " + amount;
    }
}
