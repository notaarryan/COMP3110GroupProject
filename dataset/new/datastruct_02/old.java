package com.example.school;

import java.util.Locale;

/**
 * Collects the scores for one course and reports simple statistics.
 */
public class Gradebook {

    private static final String[] LETTERS = {"A", "B", "C", "D", "F"};
    private static final double[] CUTOFFS = {80.0, 70.0, 60.0, 50.0, 0.0};

    private final String course;
    private final double[] scores = new double[200];
    private int count;

    public Gradebook(String course) {
        this.course = course;
    }

    public void record(double score) {
        if (score < 0 || score > 100) {
            throw new IllegalArgumentException("score out of range: " + score);
        }
        scores[count] = score;
        count++;
    }

    public double average() {
        if (count == 0) {
            return 0.0;
        }
        double total = 0.0;
        for (int i = 0; i < count; i++) {
            total += scores[i];
        }
        return total / count;
    }

    public double highest() {
        double best = 0.0;
        for (int i = 0; i < count; i++) {
            best = Math.max(best, scores[i]);
        }
        return best;
    }

    public String letterFor(double score) {
        for (int i = 0; i < CUTOFFS.length; i++) {
            if (score >= CUTOFFS[i]) {
                return LETTERS[i];
            }
        }
        return LETTERS[LETTERS.length - 1];
    }

    public String report() {
        double mean = average();
        return String.format(Locale.ROOT, "%s: %.1f (%s)", course, mean, letterFor(mean));
    }
}
