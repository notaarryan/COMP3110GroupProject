package org.example.io;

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

    public static int lastSeparatorIndex(final String fileName) {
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
        final int dotIndex = fileName.lastIndexOf(EXTENSION_SEPARATOR);
        final int lastSeparator = lastSeparatorIndex(fileName);
        return lastSeparator > dotIndex ? NOT_FOUND : dotIndex;
    }

    public static String getName(final String fileName) {
        if (fileName == null) {
            return null;
        }
        final int index = lastSeparatorIndex(fileName);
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
        final int index = lastSeparatorIndex(fileName);
        if (index == NOT_FOUND) {
            return "";
        }
        return fileName.substring(0, index + 1);
    }

    public static boolean isExtension(final String fileName, final String ext) {
        if (fileName == null) {
            return false;
        }
        if (ext == null || ext.isEmpty()) {
            return indexOfExtension(fileName) == NOT_FOUND;
        }
        return Objects.equals(getExtension(fileName), ext);
    }
}
