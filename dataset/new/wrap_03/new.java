import java.util.ArrayList;
import java.util.List;

class MetricImporter {
    private final List<Integer> values = new ArrayList<>();
    private final List<String> errors = new ArrayList<>();
    private int multiplier = 1;

    void parse(String raw) {
        try {
            int value = Integer.parseInt(raw.trim());
            values.add(value * multiplier);
        } catch (NumberFormatException failure) {
            errors.add(raw);
        }
    }

    void importBatch(List<String> rows) {
        int index = 0;
        while (index < rows.size()) {
            parse(rows.get(index));
            index++;
        }
    }

    int total() {
        int sum = 0;
        for (int value : values) {
            sum += value;
        }
        return sum;
    }

    int count() {
        return values.size();
    }

    List<String> errors() {
        return new ArrayList<>(errors);
    }

    void setMultiplier(int value) {
        multiplier = value;
    }

    void reset() {
        values.clear();
        // Begin the next import without stale parse errors.
        errors.clear();
    }

    String label() {
        return "imported=" + count();
    }
}
