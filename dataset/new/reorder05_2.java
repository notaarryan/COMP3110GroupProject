import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import java.util.StringJoiner;

final class ReceiptExporter {
    record Item(String name, int quantity, int unitCents) {}

    private static final DateTimeFormatter TIMESTAMP = DateTimeFormatter
        .ofPattern("uuuu-MM-dd HH:mm:ss", Locale.ROOT).withZone(ZoneOffset.UTC);

    String export(Instant issuedAt, List<Item> items) {
        StringJoiner rows = new StringJoiner("\n");
        rows.add("Issued at: " + TIMESTAMP.format(issuedAt));
        for (Item item : items) {
            rows.add(formatItem(item));
        }
        rows.add("Total: " + money(totalCents(items)));
        return rows.toString();
    }

    private static String formatItem(Item item) {
        long lineTotal = (long) item.quantity() * item.unitCents();
        return item.quantity() + " x " + item.name() + ": " + money(lineTotal);
    }

    private static long totalCents(List<Item> items) {
        long total = 0;
        for (Item item : items) {
            total += (long) item.quantity() * item.unitCents();
        }
        return total;
    }

    private static String money(long cents) {
        // Keep decimal digits independent of the workstation locale.
        return String.format(Locale.ROOT, "$%d.%02d", cents / 100, cents % 100);
    }
}
