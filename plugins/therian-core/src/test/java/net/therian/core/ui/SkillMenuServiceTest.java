package net.therian.core.ui;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.stream.IntStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SkillMenuServiceTest {

    @Test
    void mapsAllTwentyEightSkillsToTheInnerFourRows() {
        List<Integer> expected = List.of(
                10, 11, 12, 13, 14, 15, 16,
                19, 20, 21, 22, 23, 24, 25,
                28, 29, 30, 31, 32, 33, 34,
                37, 38, 39, 40, 41, 42, 43
        );

        List<Integer> actual = IntStream.range(0, expected.size())
                .map(SkillMenuService::skillSlot)
                .boxed()
                .toList();

        assertEquals(expected, actual);
        assertEquals(-1, SkillMenuService.skillSlot(-1));
        assertEquals(-1, SkillMenuService.skillSlot(28));
    }

    @Test
    void calculatesPageCountAtBoundaries() {
        assertEquals(1, SkillMenuService.pageCountFor(0));
        assertEquals(1, SkillMenuService.pageCountFor(1));
        assertEquals(1, SkillMenuService.pageCountFor(28));
        assertEquals(2, SkillMenuService.pageCountFor(29));
        assertEquals(2, SkillMenuService.pageCountFor(56));
        assertEquals(3, SkillMenuService.pageCountFor(57));
    }

    @Test
    void rejectsNegativeCatalogueSize() {
        assertThrows(IllegalArgumentException.class,
                () -> SkillMenuService.pageCountFor(-1));
    }
}
