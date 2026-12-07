import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

class ConfigReader {
    private final List<String> warnings = new ArrayList<>();
    private boolean verbose = false;

    List<String> read(Path path) throws IOException {
        List<String> lines = new ArrayList<>();
        try {
            lines.addAll(Files.readAllLines(path));
        } catch (IOException failure) {
            warnings.add(failure.getMessage());
            throw failure;
        }
        return lines;
    }

    void report(String message) {
        if (verbose) {
            System.out.println(message);
        }
    }

    List<String> entries(List<String> lines) {
        List<String> result = new ArrayList<>();
        for (String line : lines) {
            String value = line.trim();
            if (!value.isEmpty() && !value.startsWith("#")) {
                result.add(value);
            }
        }
        return result;
    }

    boolean hasWarnings() {
        return !warnings.isEmpty();
    }

    List<String> warnings() {
        return new ArrayList<>(warnings);
    }

    void setVerbose(boolean enabled) {
        verbose = enabled;
    }

    void clearWarnings() {
        // Begin the next configuration read without stale warnings.
        warnings.clear();
    }
}
