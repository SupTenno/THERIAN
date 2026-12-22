package net.therian.core.skills;

/** Calculates stable page ranges for the mentor skill catalogue. */
final class MentorMenuPaging {
    static final int SKILLS_PER_PAGE = 45;

    private MentorMenuPaging() {
    }

    static PageRange range(int totalSkills, int requestedPage) {
        if (totalSkills < 0) {
            throw new IllegalArgumentException("Total skill count cannot be negative");
        }
        int pageCount = Math.max(1, (int) (((long) totalSkills + SKILLS_PER_PAGE - 1)
                / SKILLS_PER_PAGE));
        if (requestedPage < 0 || requestedPage >= pageCount) {
            throw new IllegalArgumentException("Requested mentor page is outside the catalogue");
        }
        int start = requestedPage * SKILLS_PER_PAGE;
        int end = (int) Math.min((long) totalSkills, (long) start + SKILLS_PER_PAGE);
        return new PageRange(start, end, requestedPage, pageCount);
    }

    static int previousPage(PageRange page) {
        return page.pageIndex() > 0 ? page.pageIndex() - 1 : -1;
    }

    static int nextPage(PageRange page) {
        return page.pageIndex() + 1 < page.pageCount() ? page.pageIndex() + 1 : -1;
    }

    record PageRange(int fromIndex, int toIndex, int pageIndex, int pageCount) {
    }
}
