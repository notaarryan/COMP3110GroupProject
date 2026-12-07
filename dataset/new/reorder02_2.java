import java.util.List;

final class ReleaseSummary {
    record Release(String name, List<String> fixes, List<String> notices) {}

    String render(Release release) {
        StringBuilder fixes = new StringBuilder();
        StringBuilder notices = new StringBuilder();
        for (String notice : release.notices()) {
            if (!notice.isBlank()) {
                notices.append("- ").append(notice.strip()).append('\n');
            }
        }
        for (String fix : release.fixes()) {
            if (!fix.isBlank()) {
                fixes.append("- ").append(fix.strip()).append('\n');
            }
        }
        return heading(release.name()) + section("Fixes", fixes) + section("Notices", notices);
    }

    int actionableCount(Release release) {
        int fixes = 0;
        int notices = 0;
        for (String notice : release.notices()) {
            if (notice.startsWith("Required:")) {
                notices++;
            }
        }
        for (String fix : release.fixes()) {
            if (fix.startsWith("Required:")) {
                fixes++;
            }
        }
        return fixes + notices;
    }

    private static String heading(String name) {
        return "# " + name.strip() + "\n\n";
    }

    private static String section(String label, StringBuilder body) {
        return body.length() == 0 ? "" : "## " + label + "\n" + body + "\n";
    }
}
