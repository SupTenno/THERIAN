package net.therian.core.skills;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class MentorMenuPagingTest {
    @Test
    void keepsEmptyCatalogueOnOneEmptyPage() {
        assertEquals(new MentorMenuPaging.PageRange(0, 0, 0, 1),
                MentorMenuPaging.range(0, 0));
    }

    @Test
    void keepsFortyFiveSkillsOnOnePage() {
        assertEquals(new MentorMenuPaging.PageRange(0, 45, 0, 1),
                MentorMenuPaging.range(45, 0));
    }

    @Test
    void createsSecondPageForFortySixthSkill() {
        assertEquals(new MentorMenuPaging.PageRange(45, 46, 1, 2),
                MentorMenuPaging.range(46, 1));
    }

    @Test
    void createsThirdPageWithoutDroppingLastSkill() {
        assertEquals(new MentorMenuPaging.PageRange(90, 91, 2, 3),
                MentorMenuPaging.range(91, 2));
    }

    @Test
    void largeCatalogueDoesNotOverflowPageEnd() {
        int lastPage = MentorMenuPaging.range(Integer.MAX_VALUE, 0).pageCount() - 1;

        assertEquals(new MentorMenuPaging.PageRange(
                2_147_483_625, Integer.MAX_VALUE, lastPage,
                (Integer.MAX_VALUE + 44L > Integer.MAX_VALUE
                        ? (int) ((Integer.MAX_VALUE + 44L) / 45L) : 0)),
                MentorMenuPaging.range(Integer.MAX_VALUE, lastPage));
    }

    @Test
    void navigationStopsAtFirstAndLastPages() {
        MentorMenuPaging.PageRange first = MentorMenuPaging.range(91, 0);
        MentorMenuPaging.PageRange middle = MentorMenuPaging.range(91, 1);
        MentorMenuPaging.PageRange last = MentorMenuPaging.range(91, 2);

        assertEquals(-1, MentorMenuPaging.previousPage(first));
        assertEquals(1, MentorMenuPaging.nextPage(first));
        assertEquals(0, MentorMenuPaging.previousPage(middle));
        assertEquals(2, MentorMenuPaging.nextPage(middle));
        assertEquals(1, MentorMenuPaging.previousPage(last));
        assertEquals(-1, MentorMenuPaging.nextPage(last));
    }

    @Test
    void rejectsInvalidCatalogueOrPage() {
        assertThrows(IllegalArgumentException.class, () -> MentorMenuPaging.range(-1, 0));
        assertThrows(IllegalArgumentException.class, () -> MentorMenuPaging.range(46, -1));
        assertThrows(IllegalArgumentException.class, () -> MentorMenuPaging.range(46, 2));
    }
}
