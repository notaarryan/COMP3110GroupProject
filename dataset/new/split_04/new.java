package com.example.accounts;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/**
 * Checks sign-up data before an account is created.
 */
public class UserValidator {

    private static final Pattern EMAIL = Pattern.compile("^[\\w.+-]+@[\\w-]+(\\.[\\w-]+)+$");
    private static final int MIN_PASSWORD_LENGTH = 10;
    private static final int MAX_USERNAME_LENGTH = 32;
    private static final int MIN_AGE = 13;

    private final List<String> reservedNames;

    public UserValidator(List<String> reservedNames) {
        this.reservedNames = new ArrayList<>(reservedNames);
    }

    public List<String> validate(String username, String email, String password, int age) {
        List<String> errors = new ArrayList<>();
        if (username == null
                || username.isBlank()
                || username.length() > MAX_USERNAME_LENGTH) {
            errors.add("Username must be between 1 and " + MAX_USERNAME_LENGTH + " characters");
        }
        if (username != null && reservedNames.contains(username.toLowerCase())) {
            errors.add("Username '" + username + "' is reserved");
        }
        if (email == null || !EMAIL.matcher(email).matches()) {
            errors.add("Email address is not valid");
        }
        if (!isStrongPassword(password)) {
            errors.add("Password must be at least " + MIN_PASSWORD_LENGTH
                    + " characters long and contain an upper-case letter, a lower-case letter and a digit, but it was "
                    + (password == null ? 0 : password.length()) + " characters");
        }
        if (age < MIN_AGE) {
            errors.add("Users must be at least 13 years old");
        }
        return errors;
    }

    private boolean isStrongPassword(String password) {
        if (password == null || password.length() < MIN_PASSWORD_LENGTH) {
            return false;
        }
        boolean upper = false;
        boolean lower = false;
        boolean digit = false;
        for (char c : password.toCharArray()) {
            upper |= Character.isUpperCase(c);
            lower |= Character.isLowerCase(c);
            digit |= Character.isDigit(c);
        }
        return upper && lower && digit;
    }

    public void requireValid(String username, String email, String password, int age) {
        List<String> errors = validate(username, email, password, age);
        if (!errors.isEmpty()) {
            throw new IllegalArgumentException(String.join("; ", errors));
        }
    }

    public static UserValidator withDefaults() {
        return new UserValidator(List.of("admin", "root", "support", "system",
                "moderator", "help", "billing", "security"));
    }
}
