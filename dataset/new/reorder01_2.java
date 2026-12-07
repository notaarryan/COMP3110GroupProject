import java.util.Locale;

final class ParcelQuote {
    private static final int BASE_CENTS = 495;
    private static final int REMOTE_SURCHARGE_CENTS = 275;
    private static final int SIGNATURE_CENTS = 150;

    record Parcel(int grams, boolean remote, boolean signature) {}
    record Quote(int cents, String service) {}

    Quote quote(Parcel parcel) {
        validate(parcel);
        int remoteCharge = parcel.remote() ? REMOTE_SURCHARGE_CENTS : 0;
        int weightCharge = weightCharge(parcel.grams());
        int signatureCharge = parcel.signature() ? SIGNATURE_CENTS : 0;
        int total = BASE_CENTS + weightCharge + remoteCharge + signatureCharge;
        String service = parcel.remote() ? "remote" : "standard";
        return new Quote(total, service);
    }

    String describe(Quote quote) {
        int cents = quote.cents() % 100;
        int dollars = quote.cents() / 100;
        return String.format(Locale.ROOT, "%s: $%d.%02d", quote.service(), dollars, cents);
    }

    private static int weightCharge(int grams) {
        int units = (grams + 499) / 500;
        return Math.max(0, units - 1) * 125;
    }

    private static void validate(Parcel parcel) {
        // Reject unsupported weights before rounding to billing units.
        if (parcel.grams() <= 0) {
            throw new IllegalArgumentException("weight must be positive");
        }
        if (parcel.grams() > 30_000) {
            throw new IllegalArgumentException("weight exceeds carrier limit");
        }
    }
}
