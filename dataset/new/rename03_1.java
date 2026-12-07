package org.example.io;

import java.util.Locale;
import java.util.Objects;

/**
 * File name helpers that work with both Unix and Windows separators.
 *
 * Adapted from Apache Commons IO, org.apache.commons.io.FilenameUtils
 * (Apache License 2.0). Simplified for the LHDiff dataset.
 */
public class FilenameUtils {

    public static final char EXTENSION_SEPARATOR = '.';
    private static final char UNIX_SEPARATOR = '/';
    private static final char WINDOWS_SEPARATOR = '\\';
    private static final int NOT_FOUND = -1;

    public static int indexOfLastSeparator(final String fileName) {
        if (fileName == null) {
            return NOT_FOUND;
        }
        final int lastUnixPos = fileName.lastIndexOf(UNIX_SEPARATOR);
        final int lastWindowsPos = fileName.lastIndexOf(WINDOWS_SEPARATOR);
        return Math.max(lastUnixPos, lastWindowsPos);
    }

    public static int indexOfExtension(final String fileName) {
        if (fileName == null) {
            return NOT_FOUND;
        }
        final int extensionPos = fileName.lastIndexOf(EXTENSION_SEPARATOR);
        final int lastSeparator = indexOfLastSeparator(fileName);
        return lastSeparator > extensionPos ? NOT_FOUND : extensionPos;
    }

    public static String getName(final String fileName) {
        if (fileName == null) {
            return null;
        }
        final int index = indexOfLastSeparator(fileName);
        return fileName.substring(index + 1);
    }

    public static String getBaseName(final String fileName) {
        return removeExtension(getName(fileName));
    }

    public static String getExtension(final String fileName) {
        if (fileName == null) {
            return null;
        }
        final int index = indexOfExtension(fileName);
        if (index == NOT_FOUND) {
            return "";
        }
        return fileName.substring(index + 1);
    }

    public static String removeExtension(final String fileName) {
        if (fileName == null) {
            return null;
        }
        final int index = indexOfExtension(fileName);
        if (index == NOT_FOUND) {
            return fileName;
        }
        return fileName.substring(0, index);
    }

    public static String getPath(final String fileName) {
        if (fileName == null) {
            return null;
        }
        final int index = indexOfLastSeparator(fileName);
        if (index < 0) {
            return "";
        }
        return fileName.substring(0, index + 1);
    }

    public static boolean isExtension(final String fileName, final String extension) {
        if (fileName == null) {
            return false;
        }
        if (extension == null || extension.isEmpty()) {
            return indexOfExtension(fileName) == NOT_FOUND;
        }
        return Objects.equals(getExtension(fileName), extension);
    }
}
