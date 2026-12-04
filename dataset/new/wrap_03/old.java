import java.util.ArrayList;
import java.util.List;

class MetricImporter {
    private final List<Integer> values = new ArrayList<>();
    private final List<String> errors = new ArrayList<>();
    private int multiplier = 1;

    void parse(String raw) {
        int value = Integer.parseInt(raw.trim());
        values.add(value * multiplier);
    }

    void importBatch(List<String> rows) {
        int index = 0;
        parse(rows.get(index));
        index++;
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
        errors.clear();
    }

    String label() {
        // Human-readable import summary.
        return "metrics=" + count();
    }
}
