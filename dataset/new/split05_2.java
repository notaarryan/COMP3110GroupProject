package com.example.importer;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

/**
 * Reads product rows from a CSV export and turns them into records.
 */
public class CsvImporter {

    private static final List<String> REQUIRED_COLUMNS = List.of(
            "sku", "name", "category",
            "price", "stock",
            "supplier", "updated_at");

    private final char delimiter;
    private final boolean skipInvalidRows;
    private int rejected;

    public CsvImporter(char delimiter, boolean skipInvalidRows) {
        this.delimiter = delimiter;
        this.skipInvalidRows = skipInvalidRows;
    }

    public List<Product> importFrom(Reader source,
                                    String sourceName,
                                    long maxRows,
                                    boolean trimValues) throws IOException {
        rejected = 0;
        List<Product> products = new ArrayList<>();
        try (BufferedReader reader = new BufferedReader(source)) {
            String header = reader.readLine();
            checkHeader(header, sourceName);
            String line;
            int rowNumber = 1;
            while ((line = reader.readLine()) != null && products.size() < maxRows) {
                rowNumber++;
                String[] fields = line.split(Pattern.quote(String.valueOf(delimiter)), -1);
                if (fields.length != REQUIRED_COLUMNS.size()) {
                    rejected++;
                    if (!skipInvalidRows) {
                        throw new IOException(sourceName + ": row " + rowNumber + " has " + fields.length + " fields");
                    }
                    continue;
                }
                products.add(toProduct(fields, trimValues));
            }
        }
        return products;
    }

    private void checkHeader(String header, String sourceName) throws IOException {
        if (header == null) {
            throw new IOException(sourceName + " is empty");
        }
        List<String> columns = List.of(header.toLowerCase(Locale.ROOT).split(Pattern.quote(String.valueOf(delimiter))));
        List<String> missing = REQUIRED_COLUMNS.stream()
                .filter(column -> !columns.contains(column))
                .sorted()
                .collect(Collectors.toList());
        if (!missing.isEmpty()) {
            throw new IOException(sourceName + " is missing columns " + missing);
        }
    }

    private Product toProduct(String[] fields, boolean trimValues) {
        String[] values = new String[fields.length];
        for (int i = 0; i < fields.length; i++) {
            values[i] = trimValues ? fields[i].trim() : fields[i];
        }
        return new Product(values[0], values[1], values[2],
                Double.parseDouble(values[3]), Integer.parseInt(values[4]));
    }

    public int rejectedRows() {
        return rejected;
    }

    public record Product(String sku, String name, String category, double price, int stock) {
    }
}
