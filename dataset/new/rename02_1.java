package org.example.text;

/**
 * A few null-safe String helpers.
 *
 * Adapted from Apache Commons Lang 3, org.apache.commons.lang3.StringUtils
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public final class StringUtils {

    public static final String EMPTY = "";
    public static final int INDEX_NOT_FOUND = -1;

    private StringUtils() {
    }

    public static boolean isEmpty(final CharSequence cs) {
        return cs == null || cs.length() == 0;
    }

    public static boolean isBlank(final CharSequence cs) {
        if (isEmpty(cs)) {
            return true;
        }
        for (int i = 0; i < cs.length(); i++) {
            if (!Character.isWhitespace(cs.charAt(i))) {
                return false;
            }
        }
        return true;
    }

    public static String abbreviate(final String str, final int maxWidth) {
        final String abbrevMarker = "...";
        if (isEmpty(str)) {
            return str;
        }
        if (maxWidth < abbrevMarker.length() + 1) {
            throw new IllegalArgumentException("Minimum abbreviation width is " + (abbrevMarker.length() + 1));
        }
        if (str.length() <= maxWidth) {
            return str;
        }
        return str.substring(0, maxWidth - abbrevMarker.length()) + abbrevMarker;
    }

    public static int countMatches(final CharSequence str, final char ch) {
        if (isEmpty(str)) {
            return 0;
        }
        int count = 0;
        for (int i = 0; i < str.length(); i++) {
            if (ch == str.charAt(i)) {
                count++;
            }
        }
        return count;
    }

    public static String repeat(final char ch, final int repeat) {
        if (repeat <= 0) {
            return EMPTY;
        }
        final char[] buf = new char[repeat];
        for (int i = repeat - 1; i >= 0; i--) {
            buf[i] = ch;
        }
        return new String(buf);
    }

    public static String leftPad(final String str, final int size, final char padChar) {
        if (str == null) {
            return null;
        }
        final int pads = size - str.length();
        if (pads <= 0) {
            return str;
        }
        return repeat(padChar, pads).concat(str);
    }

    public static String defaultIfEmpty(final String str, final String defaultStr) {
        return isEmpty(str) ? defaultStr : str;
    }
}
