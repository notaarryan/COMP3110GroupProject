package com.example.school;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Collects the scores for one course and reports simple statistics.
 */
public class Gradebook {

    private static final List<String> LETTERS = List.of("A", "B", "C", "D", "F");
    private static final double[] CUTOFFS = {80.0, 70.0, 60.0, 50.0, 0.0};

    private final String course;
    private final List<Double> scores = new ArrayList<>();

    public Gradebook(String course) {
        this.course = course;
    }

    public void record(double score) {
        if (score < 0 || score > 100) {
            throw new IllegalArgumentException("score out of range: " + score);
        }
        scores.add(score);
    }

    public double average() {
        if (scores.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        for (int i = 0; i < scores.size(); i++) {
            total += scores.get(i);
        }
        return total / scores.size();
    }

    public double highest() {
        double best = 0.0;
        for (int i = 0; i < scores.size(); i++) {
            best = Math.max(best, scores.get(i));
        }
        return best;
    }

    public String letterFor(double score) {
        for (int i = 0; i < CUTOFFS.length; i++) {
            if (score >= CUTOFFS[i]) {
                return LETTERS.get(i);
            }
        }
        return LETTERS.get(LETTERS.size() - 1);
    }

    public String report() {
        double mean = average();
        double top = highest();
        return String.format(Locale.ROOT, "%s: %.1f (%s), top %.1f", course, mean, letterFor(mean), top);
    }
}
